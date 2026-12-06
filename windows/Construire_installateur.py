"""Construit un installateur Windows privé à partir d'une distribution PyInstaller."""

import argparse
from collections import defaultdict
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path, PureWindowsPath
import re
import runpy
import shutil
import stat
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_LIBRARIES = (
    "PySide6-Essentials", "PySide6-Addons", "shiboken6", "Pillow",
    "opencv-python-headless", "numpy", "PyYAML", "keyring", "pywin32-ctypes",
)
PRIVATE_NAMES = {
    ".env", ".git", ".venv", ".venv-local", "__pycache__", "config.yaml", "settings.json",
    "photos", "original", "originals", "print", "prints", "sessions", "myselfieai.log", "modeles", "modele",
    "canon_sdk", "edsdk.dll", "edsimage.dll",
}


def checked_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Fichier ordinaire requis : {path}")
    return path


def checked_folder(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Dossier ordinaire requis : {path}")
    return path


def windows_x64_dll(path):
    with checked_file(path).open("rb") as file:
        if file.read(2) != b"MZ":
            raise ValueError(f"DLL Windows attendue : {path.name}")
        file.seek(0x3C)
        file.seek(struct.unpack("<I", file.read(4))[0])
        if file.read(6) != b"PE\0\0\x64\x86":
            raise ValueError(f"DLL Windows x64 attendue : {path.name}")
    return path


def runtime_files(folder, relative):
    for path in sorted(checked_folder(folder).iterdir()):
        destination = relative / path.name
        if path.name.casefold() in PRIVATE_NAMES:
            raise ValueError(f"Fichier exclu de l’installateur : {destination}")
        if path.is_dir():
            yield from runtime_files(path, destination)
        else:
            yield destination, checked_file(path)


def license_files():
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    yield PureWindowsPath("Licences", "Python.txt"), checked_file(python_license)
    for name in RUNTIME_LIBRARIES:
        try:
            package = distribution(name)
        except PackageNotFoundError:
            continue
        for entry in package.files or ():
            if entry.name.upper().startswith(("LICENSE", "NOTICE", "COPYING")):
                # Les suites de licences peuvent contenir plusieurs fichiers du même nom.
                destination = PureWindowsPath("Licences", name, *entry.parts)
                if not destination.is_absolute() and ".." not in destination.parts:
                    yield destination, checked_file(package.locate_file(entry))


def nsis_value(value):
    return str(value).replace("$", "$$").replace('"', '$\\"')


def write_manifests(files, folder):
    groups = defaultdict(list)
    for destination, source in sorted(files.items()):
        groups[destination.parent].append((destination, source))
    install = folder / "install.nsh"
    uninstall = folder / "uninstall.nsh"
    commands = []
    for directory, entries in groups.items():
        target = "$INSTDIR" if not directory.parts else f"$INSTDIR\\{nsis_value(directory)}"
        commands.append(f'SetOutPath "{target}"')
        for destination, source in entries:
            commands.append(f'File "/oname={nsis_value(destination.name)}" "{nsis_value(source)}"')
    install.write_text("\n".join(commands) + "\n", encoding="utf-8-sig")
    commands = [f'Delete "$INSTDIR\\{nsis_value(destination)}"' for destination in files]
    folders = {parent for destination in files for parent in destination.parents if parent.parts}
    for directory in sorted(folders, key=lambda value: (-len(value.parts), value)):
        commands.append(f'RMDir "$INSTDIR\\{nsis_value(directory)}"')
    uninstall.write_text("\n".join(commands) + "\n", encoding="utf-8-sig")
    return install, uninstall


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distribution", type=Path, required=True, help="Dossier contenant MySelfieAI.exe et _internal.")
    edition = parser.add_mutually_exclusive_group(required=True)
    edition.add_argument("--canon-sdk", type=Path, help="Dossier des deux DLL Canon Windows x64 pour installation privée.")
    edition.add_argument("--mise-a-jour-publique", action="store_true", help="Paquet de mise à jour livré sans SDK Canon.")
    parser.add_argument("--makensis", type=Path, required=True, help="Compilateur NSIS 3.13 ou compatible.")
    parser.add_argument("--sortie", type=Path, required=True, help="Chemin de l’installateur .exe.")
    args = parser.parse_args()
    base = args.distribution.resolve(strict=True)
    output = args.sortie.absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.casefold() != ".exe" or output.resolve().is_relative_to(base):
        parser.error("Choisir un fichier .exe de sortie en dehors de la distribution.")
    version = runpy.run_path(str(ROOT / "myselfieai" / "__init__.py"))["__version__"]
    match = re.fullmatch(r"(\d+\.\d+\.\d+)(?:rc(\d+))?", version)
    if not match:
        raise ValueError(f"Version incompatible avec les ressources Windows : {version}")
    files = {PureWindowsPath("MySelfieAI.exe"): checked_file(base / "MySelfieAI.exe")}
    for name in ("_internal", "local_manga", "windows"):
        files.update(runtime_files(base / name, PureWindowsPath(name)))
    files[PureWindowsPath("MATERIEL.md")] = checked_file(base / "MATERIEL.md")
    if args.canon_sdk is not None:
        sdk = args.canon_sdk.resolve(strict=True)
        for name in ("EDSDK.dll", "EdsImage.dll"):
            files[PureWindowsPath("canon_sdk", name)] = windows_x64_dll(sdk / name)
    files.update(license_files())
    size_kb = (sum(path.stat().st_size for path in files.values()) + 1023) // 1024

    with TemporaryDirectory(prefix="myselfieai-setup-", dir=output.parent) as temp:
        folder = Path(temp)
        install, uninstall = write_manifests(files, folder)
        candidate = folder / "MySelfieAI-Setup.exe"
        definitions = {
            "OUTPUT": candidate, "INSTALL_MANIFEST": install, "UNINSTALL_MANIFEST": uninstall,
            "APP_ICON": ROOT / "myselfieai" / "assets" / "MySelfieAI.ico",
            "VERSION": version, "VERSION_RESOURCE": f"{match[1]}.{match[2] or 0}", "SIZE_KB": size_kb,
        }
        if args.mise_a_jour_publique:
            definitions["UPDATE_PACKAGE"] = 1
        subprocess.run(
            [str(args.makensis.resolve(strict=True)), "/V3", "/INPUTCHARSET", "UTF8",
             *(f"/D{key}={value}" for key, value in definitions.items()), str(ROOT / "windows" / "MySelfieAI.nsi")],
            check=True,
        )
        shutil.move(candidate, output)
    print(f"{output.name} · {len(files)} fichiers · {output.stat().st_size:,} octets")


if __name__ == "__main__":
    main()
