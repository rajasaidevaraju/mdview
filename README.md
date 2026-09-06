# MdView - Modern Markdown Viewer

A premium, theme-aware Markdown viewer built with Python and PyQt6. Designed for speed, aesthetics, and a seamless documentation experience.

## ✨ Features
- **Adaptive Dark Mode**: Automatically follows system theme or manual override (Light/Dark/System).
- **Persistent Settings**: Remembers your theme, the order of your tabs, and the last file you opened.
- **Draggable Tabs**: Reorder your documentation tabs on the fly.
- **Premium Styling**: Syntax highlighting for code blocks, clean typography, and professional UI components.
- **Built-in Editor**: Edit any doc in place (Ctrl+E) with markdown syntax highlighting, save with Ctrl+S, and see the rendered view update instantly. Unsaved tabs are marked with a •.
- **Editor Conveniences**: Tab/Shift+Tab indent or unindent the selected lines; typing `` ` ``, `"`, `'`, `*`, `_`, `(`, `[` or `{` with text selected wraps it instead of replacing it.
- **New Documents**: Ctrl+N opens an empty tab; saving it writes the file into `docs/`. Dismiss one with its ✕ or Ctrl+W — if it has unsaved text you are asked to save, discard, or keep editing.

## 🚀 Installation & Setup

### 1. Environment Setup
```bash
# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Ubuntu Desktop Integration
To create a launcher icon in your Ubuntu app menu, run the following command (using your absolute path):

```bash
cp "/home/rajasai/niruthi v1/mdview/MdView.desktop" ~/.local/share/applications/
```

## 🛠️ Usage
Run the application from the root directory:
```bash
python src/main.py
```
Or use the provided script:
```bash
./run.sh
```

## 📂 Project Structure
- `src/main.py`: Launcher — adds `src/` to the path and calls into the package.
- `src/mdview/app.py`: Entry point; resolves the docs folder and opens the window.
- `src/mdview/window.py`: The main window — tabs, theming, file watching, edit mode.
- `src/mdview/document_tab.py`: One document: rendered view + raw editor, stacked.
- `src/mdview/browser.py`: Rendered-markdown view with click-to-copy inline code.
- `src/mdview/editor.py`: The raw editor — indentation and wrap-the-selection typing.
- `src/mdview/highlighter.py`: Markdown syntax highlighting for the editor.
- `src/mdview/render.py`: HTML post-processing (alternating table row shading).
- `src/mdview/dialogs.py`: Themed dialogs (unsaved changes).
- `src/mdview/icons.py`: SVG icons rendered through Qt's SVG module.
- `src/mdview/search.py`: The find-in-document bar (works in both views).
- `src/mdview/watcher.py`: Debounced file-system watching of the docs folder.
- `src/mdview/theme.py`: Dark-mode detection and the colour palettes.
- `src/mdview/styles.py`: Qt style sheets and the CSS for rendered markdown.
- `src/mdview/context_menu.py`: Context menu that marks disabled entries.
- `docs/`: Your markdown files reside here.
- `logo.svg`: Premium application icon.
- `MdView.desktop`: Ubuntu desktop entry configuration.
