# MdView - Modern Markdown Viewer

A premium, theme-aware Markdown viewer built with Python and PyQt6. Designed for speed, aesthetics, and a seamless documentation experience.

## ✨ Features
- **Adaptive Dark Mode**: Automatically follows system theme or manual override (Light/Dark/System).
- **Persistent Settings**: Remembers your theme, the order of your tabs, and the last file you opened.
- **Draggable Tabs**: Reorder your documentation tabs on the fly.
- **Premium Styling**: Syntax highlighting for code blocks, clean typography, and professional UI components.
- **Built-in Editor**: Edit any doc in place (Ctrl+E) with markdown syntax highlighting, save with Ctrl+S, and see the rendered view update instantly. Unsaved tabs are marked with a •. Switching between the views keeps your place: the editor opens at the passage you were reading, and the view comes back showing the lines you were editing.
- **Editor Conveniences**: Tab/Shift+Tab indent or unindent the selected lines; typing `` ` ``, `"`, `'`, `*`, `_`, `(`, `[` or `{` with text selected wraps it instead of replacing it.
- **Archive**: Tuck the document you are reading away without deleting it — it leaves the tab bar but stays in the docs folder. The toolbar's Archive button confirms first, since it acts on whichever tab is open; **Ctrl+Shift+A** and a tab's right-click menu name their target already and archive straight away.
- **Archive Drawer**: The strip along the bottom edge reports how many documents are archived; click it or press **Ctrl+Shift+B** to open a drawer that lists them beside their fully rendered contents, so you can read an archived document without unarchiving it. Unarchive brings the selected one back as a tab (double-clicking an entry does the same). The list lives in `.mdview-archive.json` inside the docs folder, so it travels with your documents; entries whose file has left the folder are dropped automatically.
- **Bundled Typography**: Inter for the interface and body text, JetBrains Mono for code, shipped with the app and registered at startup — no system install, and code never silently falls back to a proportional face.
- **New Documents**: Ctrl+N opens an empty tab; saving it writes the file into the docs folder — documents can only be saved there, under a name not already taken. Dismiss one with its ✕ or Ctrl+W — if it has unsaved text you are asked to save, discard, or keep editing.

- **Copy File Path**: Right-click a document's tab and choose *Copy file path* to put its full path on the clipboard.
- **Keyboard Shortcuts**: Press **Ctrl+/** (or the keyboard button beside the theme picker) for a panel listing every shortcut. **Ctrl+Q** quits, asking about unsaved edits first.
- **Images**: Images referenced by a relative path are loaded from `media/` at the project root — `![](diagram.png)`, or `![](../media/diagram.png)` as written from `docs/`, which other previewers understand too. Relative paths that lead anywhere else are not loaded.
- **UTF-8 Only**: Documents must be UTF-8. Opening one in another encoding explains why it can't be shown and, when the encoding can be recognised (Windows-1252, Latin-1, UTF-16/32 with a byte-order mark), offers to convert the file in place, with a preview to check first.

## 🚀 Installation & Setup

### 1. Environment Setup
```bash
# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Optional Mermaid diagrams

Install the Mermaid CLI with Node.js and ensure `mmdc` is on MdView's launch
`PATH`. The CLI uses Puppeteer and requires a compatible Chrome installation.

```bash
npm install -g @mermaid-js/mermaid-cli
```

Use a fenced Mermaid block in any Markdown document:

```mermaid
flowchart LR
    A[Open document] --> B[Preview diagram]
```

MdView renders diagrams locally in the background and caches PNGs by source and
theme. If the CLI is unavailable or a diagram fails, the preview shows its source
and a diagnostic. For CLI and browser setup, see the
[Mermaid CLI documentation](https://github.com/mermaid-js/mermaid-cli).

### 2. Ubuntu Desktop Integration
To add MdView to your app menu, run this from the project folder (after step 1):

```bash
./install-desktop.sh
```

It writes `~/.local/share/applications/MdView.desktop` from the `MdView.desktop.in` template, filled in with wherever you cloned the project. Run it again if you move the folder.

## 🛠️ Usage
Run the application from the root directory:
```bash
python src/main.py
```
Or use the provided script:
```bash
./run.sh
```