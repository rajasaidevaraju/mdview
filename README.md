# MdView - Modern Markdown Viewer

A premium, theme-aware Markdown viewer built with Python and PyQt6. Designed for speed, aesthetics, and a seamless documentation experience.

## ✨ Features
- **Adaptive Dark Mode**: Automatically follows system theme or manual override (Light/Dark/System).
- **Persistent Settings**: Remembers your theme, the order of your tabs, and the last file you opened.
- **Draggable Tabs**: Reorder your documentation tabs on the fly.
- **Premium Styling**: Syntax highlighting for code blocks, clean typography, and professional UI components.
- **Built-in Editor**: Edit any doc in place (Ctrl+E) with markdown syntax highlighting, save with Ctrl+S, and see the rendered view update instantly. Unsaved tabs are marked with a •. Switching between the views keeps your place: the editor opens at the passage you were reading, and the view comes back showing the lines you were editing.
- **Editor Conveniences**: Tab/Shift+Tab indent or unindent the selected lines; typing `` ` ``, `"`, `'`, `*`, `_`, `(`, `[` or `{` with text selected wraps it instead of replacing it.
- **Archive**: Tuck the document you are reading away without deleting it — it leaves the tab bar and moves into the docs folder's `archive/` subfolder, so the Files app shows at a glance what is archived. The toolbar's Archive button confirms first, since it acts on whichever tab is open; **Ctrl+Shift+A** and a tab's right-click menu name their target already and archive straight away.
- **Archive Drawer**: The strip along the bottom edge reports how many documents are archived; click it or press **Ctrl+Shift+B** to open a drawer that lists them beside their fully rendered contents, so you can read an archived document without unarchiving it. Unarchive moves the selected one back into the docs folder and opens it as a tab (double-clicking an entry does the same). A document is archived exactly when its file is in `archive/`: move a file in or out by hand and MdView follows. `.mdview-archive.json` in the docs folder records each one's path (`archive/notes.md`) and when it was archived; entries written by older versions, as a bare file name, have their file moved into `archive/` automatically. A name can't be reused while an archived document holds it, so unarchiving always has somewhere to go.
- **Bundled Typography**: Inter for the interface and body text, JetBrains Mono for code, shipped with the app and registered at startup — no system install, and code never silently falls back to a proportional face.
- **New Documents**: Ctrl+N opens an empty tab; saving it writes the file into the docs folder — documents can only be saved there, under a name not already taken. Dismiss one with its ✕ or Ctrl+W — if it has unsaved text you are asked to save, discard, or keep editing.

- **Delete**: Right-click a document's tab, or pick an entry in the archive drawer (its Delete button, right-click menu or the Delete key), to move the file to the system trash. It always asks first, and you can restore the file from the trash.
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

### Mermaid diagrams

Fenced `mermaid` blocks render as diagrams in the preview:

```mermaid
flowchart LR
    A[Open document] --> B[Preview diagram]
```

Diagrams are rendered locally by [merman](https://pypi.org/project/merman/) (layout)
and [resvg](https://pypi.org/project/resvg-py/) (drawing). They use the
current theme's colours and the bundled Inter font, and are cached as PNGs by
source and theme. If a diagram fails, the preview shows its source and the error.
Right-click a diagram to copy it as an image or copy its Mermaid source.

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