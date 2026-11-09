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
- `src/mdview/app.py`: Entry point; finds the remembered docs folder and opens the window.
- `src/mdview/welcome.py`: The first-run page that asks for the docs folder.
- `src/mdview/window.py`: The main window — tabs, theming, file watching, edit mode.
- `src/mdview/document_tab.py`: One document: rendered view + raw editor, stacked.
- `src/mdview/browser.py`: Rendered-markdown view with click-to-copy inline code.
- `src/mdview/editor.py`: The raw editor — indentation and wrap-the-selection typing.
- `src/mdview/highlighter.py`: Markdown syntax highlighting for the editor.
- `src/mdview/fonts.py`: Registers the bundled typefaces and hands out the font stacks.
- `src/mdview/fonts/`: Inter and JetBrains Mono (both SIL Open Font License; the licences sit beside them).
- `src/mdview/terminal.py`: Opens a system terminal at the project root.
- `src/mdview/render.py`: HTML post-processing (alternating table row shading).
- `src/mdview/dialogs.py`: Themed dialogs (unsaved changes, archiving, converting to UTF-8).
- `src/mdview/textfiles.py`: UTF-8 reading, encoding detection and conversion, safe (atomic) writes.
- `src/mdview/scroll_sync.py`: Keeps the same passage in view when switching between the viewer and the editor.
- `src/mdview/shortcuts.py`: Every keyboard shortcut in one list — the window binds them from it — and the panel that shows them.
- `src/mdview/theme_picker.py`: The toolbar's theme dropdown.
- `src/mdview/paths.py`: The project root and the `media/` folder.
- `src/mdview/archive.py`: The archive list, read from and written to `.mdview-archive.json` in the docs folder.
- `src/mdview/archive_panel.py`: The archive's bottom strip and its drawer (list + rendered preview).
- `src/mdview/icons.py`: SVG icons rendered through Qt's SVG module.
- `src/mdview/search.py`: The find-in-document bar (works in both views).
- `src/mdview/watcher.py`: Debounced file-system watching of the docs folder.
- `src/mdview/theme.py`: Dark-mode detection and the colour palettes.
- `src/mdview/styles.py`: Qt style sheets and the CSS for rendered markdown.
- `src/mdview/context_menu.py`: Context menu that marks disabled entries.
- Your markdown files live in a folder of your choosing: on first launch the app shows a welcome page with a **Choose folder…** button, and remembers the folder you pick. The toolbar's **Folder** button switches to another one; a folder passed on the command line is used for that run only.
- `media/`: Images your documents refer to by a relative path.
- `logo.svg`: Premium application icon.
- `MdView.desktop`: Ubuntu desktop entry configuration.
