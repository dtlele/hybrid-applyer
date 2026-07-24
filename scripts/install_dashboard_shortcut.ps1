# ============================================================================
# Crea un collegamento sul Desktop per avviare la dashboard Hybrid Applyer.
# Doppio click sul Desktop -> apre la GUI Tkinter.
# ============================================================================

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Desktop = [Environment]::GetFolderPath('Desktop')
$ShortcutPath = Join-Path $Desktop 'Hybrid Applyer Dashboard.lnk'
$PythonExe = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
if (-not $PythonExe) {
    $PythonExe = "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
}
$Target = $PythonExe
$Arguments = "`"$RepoRoot\dashboard.py`""
$WorkingDir = $RepoRoot

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $Target
$Shortcut.Arguments = $Arguments
$Shortcut.WorkingDirectory = $WorkingDir
$Shortcut.WindowStyle = 1
$Shortcut.IconLocation = "shell32.dll,12"  # generic app icon
$Shortcut.Description = "Hybrid Applyer — Dashboard"
$Shortcut.Save()

Write-Host "✅ Collegamento creato: $ShortcutPath" -ForegroundColor Green
Write-Host "   Doppio click per aprire la dashboard." -ForegroundColor Cyan
