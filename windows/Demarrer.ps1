param([switch]$Setup)
$ErrorActionPreference = 'Stop'
try {
    $project = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
    $python = Join-Path $project '.venv\Scripts\python.exe'
    $pythonw = Join-Path $project '.venv\Scripts\pythonw.exe'
    $ready = $false
    if (-not $project.StartsWith('\\') -and (Test-Path -LiteralPath $pythonw)) {
        $check = Start-Process -FilePath $python -ArgumentList '-c "from PySide6.QtWidgets import QApplication; import PIL,cv2,keyring,yaml"' -WindowStyle Hidden -Wait -PassThru
        $ready = ($check.ExitCode -eq 0)
    }
    if ($ready) {
        $arguments = '"' + (Join-Path $project 'main.py') + '"'
        if ($Setup) { $arguments += ' --setup' }
        Start-Process -FilePath $pythonw -ArgumentList $arguments -WorkingDirectory $project
    } else {
        # La preparation reste visible, pour suivre l'installation ou lire une erreur.
        $installer = Join-Path $PSScriptRoot 'Installer_et_lancer.cmd'
        $arguments = '/c ""' + $installer + '"'
        if ($Setup) { $arguments += ' --setup' }
        $arguments += '"'
        Start-Process -FilePath $env:ComSpec -ArgumentList $arguments -WorkingDirectory $env:TEMP
    }
} catch {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show('Demarrage impossible. Lancer windows\Installer_et_lancer.cmd pour afficher le detail.', 'MySelfieAI') | Out-Null
}
