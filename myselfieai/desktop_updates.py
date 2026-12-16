"""Mises à jour de l'installation Windows via les versions publiques MySelfieAI."""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .config import data_dir
from .release_version import TAG_PREFIX, is_stable_version
from .updater import REPOSITORY
from . import platforms


_REPOSITORY = REPOSITORY.removesuffix(".git")
_API = "https://api.github.com/repos/" + _REPOSITORY.removeprefix("https://github.com/")
_DOWNLOAD_HOSTS = {
    "github.com", "api.github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
}
_MAX_RELEASES_BYTES = 1024 * 1024
_MAX_INSTALLER_BYTES = 512 * 1024 * 1024


@dataclass(frozen=True)
class DesktopUpdate:
    version: str
    filename: str
    url: str
    size: int
    digest: str


class DownloadCancelled(RuntimeError):
    pass


class GitHubRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if (url.scheme != "https" or url.netloc not in _DOWNLOAD_HOSTS
                or url.username is not None or url.password is not None):
            raise URLError("Redirection de mise à jour hors de GitHub.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def version_order(value):
    match = re.fullmatch(r"(\d{1,5})\.(\d{1,5})\.(\d{1,5})(?:rc(\d{1,5}))?", value)
    if not match:
        raise ValueError("Version MySelfieAI invalide.")
    major, minor, patch, candidate = match.groups()
    return int(major), int(minor), int(patch), candidate is None, int(candidate or 0)


def open_url(url, accept):
    headers = {"User-Agent": "MySelfieAI Desktop Updater", "Accept": accept}
    if url.startswith(_API + "/"):
        headers["X-GitHub-Api-Version"] = "2026-03-10"
    return build_opener(GitHubRedirects()).open(Request(url, headers=headers), timeout=12)


def release_update(release):
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith(TAG_PREFIX):
        return None
    version = tag.removeprefix(TAG_PREFIX)
    if not is_stable_version(version):
        return None
    filename = ('MySelfieAI-Linux-amd64.deb' if platforms.is_linux()
                else f'MySelfieAI-Mise-a-jour-{version}-Windows-x64.exe')
    url = f"{_REPOSITORY}/releases/download/{tag}/{filename}"
    for asset in release.get("assets") or ():
        if not isinstance(asset, dict) or asset.get("name") != filename or asset.get("state") != "uploaded":
            continue
        size = asset.get("size")
        digest = asset.get("digest")
        if (type(size) is int and 0 < size <= _MAX_INSTALLER_BYTES and isinstance(digest, str)
                and re.fullmatch(r"sha256:[a-f0-9]{64}", digest) and asset.get("browser_download_url") == url):
            return DesktopUpdate(version, filename, url, size, digest.split(":", 1)[1])
    return None


def available_update(installed_version):
    with open_url(_API + "/releases?per_page=30", "application/vnd.github+json") as response:
        payload = response.read(_MAX_RELEASES_BYTES + 1)
    if len(payload) > _MAX_RELEASES_BYTES:
        raise ValueError("Liste des mises à jour trop volumineuse.")
    releases = json.loads(payload)
    if not isinstance(releases, list):
        raise ValueError("Réponse GitHub inattendue.")
    current = version_order(installed_version)
    updates = (release_update(release) for release in releases)
    return max((update for update in updates if update and version_order(update.version) > current),
               default=None, key=lambda update: version_order(update.version))


def download_update(update, cancelled, progress):
    folder = data_dir() / "updates"
    folder.mkdir(parents=True, exist_ok=True)
    staging = Path(mkdtemp(prefix="download-", dir=folder))
    installer = staging / update.filename
    try:
        digest = sha256()
        received = 0
        with open_url(update.url, "application/octet-stream") as response, installer.open("xb") as file:
            while not cancelled.is_set():
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > update.size:
                    raise ValueError("La taille du fichier téléchargé ne correspond pas à la version publiée.")
                digest.update(chunk)
                file.write(chunk)
                progress(min(99, received * 100 // update.size))
        if cancelled.is_set():
            raise DownloadCancelled()
        if received != update.size or digest.hexdigest() != update.digest:
            raise ValueError("L’intégrité du fichier téléchargé n’a pas pu être confirmée.")
        if sys.platform == "win32":
            Path(f"{installer}:Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n", encoding="ascii")
        progress(100)
        return installer
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


_APPLY_UPDATE = r"""
$ErrorActionPreference = 'Stop'
$file = $env:MYSELFIEAI_UPDATE_FILE
$app = $env:MYSELFIEAI_UPDATE_EXE
$work = [IO.Path]::GetFullPath((Split-Path -LiteralPath $app))
$suffix = [Guid]::NewGuid().ToString('N')
$stage = Join-Path $work ".myselfieai-stage-$suffix"
$backup = Join-Path $work ".myselfieai-backup-$suffix"
$changes = [Collections.Generic.List[object]]::new()
$lock = $null
$completed = $false
$canRestart = $true

function Assert-LocalPath([string]$path) {
    $current = [IO.Path]::GetFullPath($path)
    if ($current -ine $work -and -not $current.StartsWith(
            $work + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Fichier hors du dossier de MySelfieAI.'
    }
    while ($true) {
        $entry = Get-Item -LiteralPath $current -Force -ErrorAction SilentlyContinue
        if ($entry -and ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Dossier de mise a jour redirige.'
        }
        if ($current -ieq $work) { break }
        $current = Split-Path -LiteralPath $current
    }
}

function Remove-Staging([string]$path) {
    if (Test-Path -LiteralPath $path) {
        Assert-LocalPath $path
        if ((Split-Path -LiteralPath $path) -ine $work -or
            (Split-Path -Path $path -Leaf) -notmatch '^\.myselfieai-(stage|backup)-[a-f0-9]{32}$') {
            throw 'Chemin de nettoyage inattendu.'
        }
        Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Read-Sha256([string]$path) {
    $stream = [IO.File]::OpenRead($path)
    $hash = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($hash.ComputeHash($stream)).Replace('-', '')
    } finally {
        $hash.Dispose()
        $stream.Dispose()
    }
}

try {
    $previous = Get-Process -Id ([int]$env:MYSELFIEAI_UPDATE_PARENT) -ErrorAction SilentlyContinue
    if ($previous -and -not $previous.WaitForExit(45000)) {
        throw 'MySelfieAI est encore ouvert.'
    }
    $lock = [IO.File]::Open($env:MYSELFIEAI_UPDATE_LOCK, 'OpenOrCreate', 'ReadWrite', 'ReadWrite')
    $lock.Lock(0, 1)
    if ((Read-Sha256 $file) -ine $env:MYSELFIEAI_UPDATE_DIGEST) {
        throw 'Le fichier de mise a jour a change.'
    }
    Assert-LocalPath $work
    $setup = Start-Process -FilePath $file -ArgumentList "/S /MSB_STAGE /D=$stage" -WorkingDirectory $work -WindowStyle Hidden -PassThru
    $setup.WaitForExit()
    if ($setup.ExitCode -ne 0) { throw "Installateur Windows : code $($setup.ExitCode)." }
    foreach ($required in @('MySelfieAI.exe', 'Desinstaller.exe', '_internal/python312.dll')) {
        if (-not (Test-Path -LiteralPath (Join-Path $stage $required) -PathType Leaf)) {
            throw 'Le paquet de mise a jour est incomplet.'
        }
    }
    $reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\MySelfieAI.MySelfieBooth.17CB793D'
    if ((Get-ItemProperty -LiteralPath $reg -Name InstallLocation).InstallLocation -ine $work) {
        throw 'Le dossier enregistre de MySelfieAI a change.'
    }
    $files = Get-ChildItem -LiteralPath $stage -Recurse -File -Force |
        Sort-Object @{Expression={ $_.Name -ieq 'MySelfieAI.exe' }}, FullName
    foreach ($source in $files) {
        Assert-LocalPath $source.FullName
        $relative = $source.FullName.Substring($stage.Length + 1)
        $target = Join-Path $work $relative
        $saved = Join-Path $backup $relative
        Assert-LocalPath $target
        if (Test-Path -LiteralPath $target -PathType Container) {
            throw 'Un dossier occupe un emplacement reserve au programme.'
        }
        $change = @{ Target = $target; Saved = $saved; Applied = $false }
        $changes.Add($change)
        [void][IO.Directory]::CreateDirectory((Split-Path -LiteralPath $target))
        if (Test-Path -LiteralPath $target -PathType Leaf) {
            [void][IO.Directory]::CreateDirectory((Split-Path -LiteralPath $saved))
            Move-Item -LiteralPath $target -Destination $saved
        }
        Move-Item -LiteralPath $source.FullName -Destination $target
        $change.Applied = $true
    }
    Set-ItemProperty -LiteralPath $reg -Name DisplayVersion -Value $env:MYSELFIEAI_UPDATE_VERSION
    $completed = $true
} catch {
    $errorText = $_.Exception.Message
    for ($index = $changes.Count - 1; $index -ge 0; $index--) {
        $change = $changes[$index]
        try {
            if ($change.Applied) { Remove-Item -LiteralPath $change.Target -Force }
            if (Test-Path -LiteralPath $change.Saved -PathType Leaf) {
                Move-Item -LiteralPath $change.Saved -Destination $change.Target
            }
        } catch {
            $canRestart = $false
        }
    }
    if (-not $canRestart) { $errorText += " La sauvegarde reste dans : $backup" }
    Add-Content -LiteralPath $env:MYSELFIEAI_UPDATE_LOG -Encoding UTF8 -Value "Echec de la mise a jour : $errorText"
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show("La mise a jour a echoue. $errorText", 'MySelfieAI')
} finally {
    if ($lock) { $lock.Dispose() }
    Remove-Staging $stage
    if ($canRestart) { Remove-Staging $backup }
}
if ($completed) {
    Remove-Item -LiteralPath $file -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Split-Path -LiteralPath $file) -ErrorAction SilentlyContinue
}
if ($canRestart -and (Test-Path -LiteralPath $app -PathType Leaf)) {
    if ($env:MYSELFIEAI_UPDATE_WINDOWED -eq '1') {
        Start-Process -FilePath $app -WorkingDirectory $work -ArgumentList '--windowed'
    } else {
        Start-Process -FilePath $app -WorkingDirectory $work
    }
}
"""


def installed_app():
    if platforms.is_linux():
        from .platforms.linux.updates import installed_app as linux_app
        return linux_app()
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    executable = Path(sys.executable).resolve()
    return executable if (executable.parent / "Desinstaller.exe").is_file() else None


def schedule_update(installer, update, windowed):
    if platforms.is_linux():
        from .platforms.linux.updates import schedule_update as schedule_linux
        return schedule_linux(installer, update, windowed)
    executable = installed_app()
    if executable is None:
        raise RuntimeError("Cette mise à jour nécessite une installation Windows de MySelfieAI.")
    root = data_dir()
    environment = os.environ.copy()
    # Windows PowerShell doit retrouver ses modules si l'application a été lancée depuis PowerShell 7.
    environment.pop("PSModulePath", None)
    environment.update(
        MYSELFIEAI_UPDATE_FILE=str(installer),
        MYSELFIEAI_UPDATE_DIGEST=update.digest,
        MYSELFIEAI_UPDATE_VERSION=update.version,
        MYSELFIEAI_UPDATE_EXE=str(executable),
        MYSELFIEAI_UPDATE_PARENT=str(os.getpid()),
        MYSELFIEAI_UPDATE_WINDOWED="1" if windowed else "0",
        MYSELFIEAI_UPDATE_LOCK=str(root / "myselfieai.lock"),
        MYSELFIEAI_UPDATE_LOG=str(root / "mise-a-jour.log"),
    )
    powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    subprocess.Popen([str(powershell), "-NoProfile", "-NonInteractive", "-Command", _APPLY_UPDATE],
                     cwd=root, env=environment, creationflags=subprocess.CREATE_NO_WINDOW,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
