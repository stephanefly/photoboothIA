"""Adapter l’ancien raccourci de mise à jour après le déplacement des .cmd."""
import logging
import os
from pathlib import Path
import subprocess
import sys


REPAIR_SCRIPT = r"""+$ErrorActionPreference = 'Stop'
$project = $env:MYSELFIEAI_SHORTCUT_PROJECT
$link = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Mettre a jour MySelfieAI.lnk'
if (Test-Path -LiteralPath $link) {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($link)
    $old = Join-Path $project 'Mettre_a_jour.cmd'
    if ($shortcut.TargetPath -ieq $old) {
        $shortcut.TargetPath = Join-Path $project 'windows\Mettre_a_jour.cmd'
        $shortcut.WorkingDirectory = $project
        $shortcut.Save()
    }
}
"""


def repair_update_shortcut(root=None):
    root = Path(root or Path(__file__).resolve().parents[1]).resolve()
    if sys.platform != "win32" or not (root / ".git").exists() or not (root / "windows" / "Mettre_a_jour.cmd").is_file():
        return False
    env = os.environ.copy()
    env["MYSELFIEAI_SHORTCUT_PROJECT"] = str(root)
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", REPAIR_SCRIPT],
                                env=env, capture_output=True, timeout=10,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode == 0:
            return True
    except (OSError, subprocess.TimeoutExpired):
        pass
    logging.warning("Raccourci de mise à jour non vérifié. Au besoin, relancer windows/Installer_et_lancer.cmd.")
    return False
