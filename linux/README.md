# Installing MdView on Linux

Run these from the project folder.

## 1. Set up Python

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

On Ubuntu and Debian, `python3 -m venv` may first need `sudo apt install python3-venv`.

## 2. Add MdView to the app menu

```bash
./linux/install-desktop.sh
```

This writes `~/.local/share/applications/MdView.desktop` from the `MdView.desktop.in` template, filled in with wherever you cloned the project. Run it again if you move the folder.

## Run without installing

```bash
./linux/run.sh
```

## Uninstall

Delete `~/.local/share/applications/MdView.desktop`, then the project folder.
