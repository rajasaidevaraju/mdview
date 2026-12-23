# Set up MdView on Windows: a virtual environment, the dependencies and a
# Start menu shortcut. Run it again if you move the project.

$ErrorActionPreference = "Stop"

# The project folder, one above this script's
$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root "venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"

if (-not (Test-Path -LiteralPath $VenvPython)) {
    # The py launcher first: a bare "python" can be the Microsoft Store's stub
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3 -m venv $Venv
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        & python -m venv $Venv
    } else {
        throw "Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/windows/"
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not create the virtual environment. Is Python 3.10 or newer installed?" }
}

& $VenvPython -c "import sys; sys.exit(sys.version_info < (3, 10))"
if ($LASTEXITCODE -ne 0) { throw "MdView needs Python 3.10 or newer. Install it, delete the venv folder and try again." }

& $VenvPython -m pip install -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Could not install the dependencies." }

$Target = Join-Path ([Environment]::GetFolderPath("Programs")) "MdView.lnk"
$Shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($Target)
# pythonw: no console window behind the app
$Shortcut.TargetPath = Join-Path $Venv "Scripts\pythonw.exe"
$Shortcut.Arguments = '"' + (Join-Path $Root "src\main.py") + '"'
$Shortcut.WorkingDirectory = $Root
$Shortcut.IconLocation = Join-Path $PSScriptRoot "MdView.ico"
$Shortcut.Description = "Modern Markdown Viewer"
$Shortcut.Save()

Write-Host "Installed $Target"
