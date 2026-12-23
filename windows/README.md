# Installing MdView on Windows

> **Windows support is experimental.** The installer has not been tested on Windows yet. Known problems: saving a document fails, and the button that opens a terminal finds none.

## 1. Install Python

Get 64-bit Python 3.10 or newer from [python.org](https://www.python.org/downloads/windows/).

## 2. Install MdView

In PowerShell or Command Prompt, from the project folder:

```bat
powershell -ExecutionPolicy Bypass -File windows\install.ps1
```

This creates the `venv` folder, installs the dependencies into it and adds MdView to the Start menu. If you move the folder later, delete `venv` and run it again.

## Run without the Start menu

```bat
windows\run.bat
```

## Uninstall

Delete `%APPDATA%\Microsoft\Windows\Start Menu\Programs\MdView.lnk`, then the project folder.
