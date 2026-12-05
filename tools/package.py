"""Construit l'archive de livraison, sans caches, secrets ni sessions de test."""
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile


def main():
    root = Path(__file__).resolve().parents[1]
    report = ET.parse(root / "tests_results.xml").getroot()
    suites = list(report.iter("testsuite"))
    if not suites or any(int(s.get("failures", 0)) or int(s.get("errors", 0)) for s in suites):
        raise RuntimeError("Rapport de tests absent ou en échec : livraison refusée.")
    target = root.parent / "MySelfieAI_prototype_Windows11.zip"
    count = 0
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(root)
            if not path.is_file() or any(p in {".git", "__pycache__", ".pytest_cache", ".venv", ".venv-local", "modele", "cache_telechargement", "sessions", "dist", "build", "canon_sdk", "drivers", "artifacts"} for p in relative.parts):
                continue
            if path.name.lower() in {".env", "settings.json", "config.yaml", "config.yml"} or path.name.startswith(".env.") or path.suffix.lower() in {".key", ".pyc", ".log", ".dll", ".msi", ".exe"}:
                continue
            name = "MySelfieAI/" + relative.as_posix()
            if path.suffix == ".cmd":
                # Fichiers batch ASCII, avec fins de ligne Windows.
                archive.writestr(name, path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\n", "\r\n"))
            else:
                archive.write(path, name)
            count += 1
    with ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Archive corrompue.")
        required = {"MySelfieAI/" + name for name in (
            "main.py", "README.md", "MATERIEL.md", "VERIFICATION.md",
            "windows/Aide_materiel.cmd", "windows/Configurer.cmd", "windows/Demarrer.ps1",
            "windows/Installer_et_lancer.cmd", "windows/Installer_IA_locale.cmd",
            "windows/Preparer_local.cmd", "windows/Preparer_Python.cmd")}
        if not required.issubset(archive.namelist()):
            raise RuntimeError("Archive incomplète.")
    print(f"Archive validée : {target} ({target.stat().st_size} octets, {count} fichiers)")


if __name__ == "__main__":
    main()
