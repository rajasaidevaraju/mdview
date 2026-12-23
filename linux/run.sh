#!/bin/bash
# Script to run the Markdown Viewer app

# The project folder, one above this script's
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." && pwd )"

echo "Starting Markdown Viewer..."
"$DIR/venv/bin/python" "$DIR/src/main.py" "$@"
