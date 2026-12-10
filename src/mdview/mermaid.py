"""Local Mermaid CLI rendering and persistent PNG cache."""

import hashlib
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt6.QtCore import QStandardPaths

# A separate queue keeps a slow browser launch from delaying Markdown previews.
worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mdview-mermaid")
SCALE = 2


def render_diagram(source, theme):
    cache = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.CacheLocation)) / "mermaid"
    digest = hashlib.sha256(f"png-v1:{SCALE}:{theme}\0{source}".encode()).hexdigest()
    path = cache / f"{digest}.png"
    if path.is_file():
        return path
    cli = shutil.which("mmdc")
    if cli is None:
        raise ValueError("Install @mermaid-js/mermaid-cli and make mmdc available on PATH.")
    cache.mkdir(parents=True, exist_ok=True)
    # Publish only finished images, including across concurrent app instances.
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        output = Path(tmp) / "diagram.png"
        try:
            result = subprocess.run(
                [cli, "-i", "-", "-o", str(output), "-t", theme,
                 "-b", "transparent", "-s", str(SCALE)],
                input=source, encoding="utf-8", errors="replace",
                capture_output=True, timeout=45)
        except subprocess.TimeoutExpired:
            raise ValueError("Rendering timed out.") from None
        if result.returncode or not output.is_file():
            message = result.stderr.strip().splitlines()
            raise ValueError(next((line.strip() for line in message if line.strip()),
                                  "Mermaid CLI could not render this diagram.")[:240])
        os.replace(output, path)
    return path
