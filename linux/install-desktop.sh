#!/bin/bash
# Add MdView to the desktop's app menu, pointing at wherever the project is.
#
# A .desktop file needs absolute paths, so it is generated from
# MdView.desktop.in rather than shipped ready-made. Run it again if you move
# the project.

set -euo pipefail

# The project folder, one above this script's
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." && pwd )"
TARGET_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
TARGET="$TARGET_DIR/MdView.desktop"

if [ ! -x "$DIR/venv/bin/python3" ]; then
    echo "No virtual environment at $DIR/venv — set it up first (see README)." >&2
    exit 1
fi

mkdir -p "$TARGET_DIR"
# One pass over the template, so a folder name can't be substituted twice
"$DIR/venv/bin/python3" -I - "$DIR" "$DIR/linux/MdView.desktop.in" "$TARGET" <<'PY'
import re, sys
folder, template, target = sys.argv[1:]
# Inside Exec's quotes, \ " ` and $ are backslash-escaped; then every
# backslash is escaped again for the file's string syntax
exec_dir = re.sub(r'([\\"`$])', r'\\\1', folder).replace('\\', '\\\\')
plain_dir = folder.replace('\\', '\\\\')
values = {"APP_DIR_EXEC": exec_dir, "APP_DIR": plain_dir}
with open(template, encoding="utf-8") as f:
    text = re.sub(r"@(APP_DIR_EXEC|APP_DIR)@", lambda m: values[m.group(1)], f.read())
with open(target, "w", encoding="utf-8") as f:
    f.write(text)
PY
chmod +x "$TARGET"
command -v update-desktop-database >/dev/null && update-desktop-database "$TARGET_DIR" || true

echo "Installed $TARGET"
