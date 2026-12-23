# MdView - Modern Markdown Viewer

A premium, theme-aware Markdown viewer built with Python and PyQt6. Designed for speed, aesthetics, and a seamless documentation experience.

![A document with a Mermaid diagram and a table, beside the explorer](media/screenshots/light.png)

## Screenshots

**Dark theme**, with highlighted code blocks:

![A setup guide in the dark theme](media/screenshots/dark.png)

**Built-in editor**, with Markdown highlighting:

![The same guide open in the editor](media/screenshots/editor.png)

## Features
- **Adaptive Dark Mode**: Automatically follows the system theme, also when it changes while MdView is open, or a manual override (Light/Dark/System).
- **Persistent Settings**: Remembers your theme, the window's size, the explorer's width and which of its folders are open, and the last file you opened.
- **Window**: The toolbar doubles as the title bar, and the window's corners are rounded unless it is maximized or full screen.
- **Explorer**: Documents are listed down the left side as a tree of the docs folder, like a code editor's explorer: subfolders first, then documents, alphabetically. Group documents by putting them in subfolders: make one with the explorer's *New folder* button or right-click menu, then drag documents (or whole folders) onto it. Groups are real folders, so the Files app and git see them too, and folders made outside MdView show up on their own. Right-click a folder to add a document or folder inside it, rename it (F2) or delete it (Del) — deleting moves it and its documents to the trash after asking. Open documents keep their unsaved edits when they or their folder are moved or renamed. **Ctrl+B** shows or hides the explorer, and **Ctrl+Shift+E** jumps to it; hidden folders and `archive/` are not listed.
- **Premium Styling**: Syntax highlighting for code blocks, clean typography, and professional UI components.
- **Built-in Editor**: Edit any doc in place (Ctrl+E) with markdown syntax highlighting, save with Ctrl+S, and see the rendered view update instantly. Unsaved documents are marked with a • in the explorer. Switching between the views keeps your place: the editor opens at the passage you were reading, and the view comes back showing the lines you were editing.
- **Editor Conveniences**: Tab/Shift+Tab indent or unindent the selected lines; typing `` ` ``, `"`, `'`, `*`, `_`, `(`, `[` or `{` with text selected wraps it instead of replacing it.
- **Archive**: Tuck the document you are reading away without deleting it — it leaves the explorer and moves into the docs folder's `archive/` subfolder, so the Files app shows at a glance what is archived. The toolbar's Archive button confirms first, since it acts on whichever document is open; **Ctrl+Shift+A** and a document's right-click menu in the explorer name their target already and archive straight away.
- **Archive Drawer**: The archive button on the right of the toolbar shows how many documents are archived; click it or press **Ctrl+Shift+B** to open a drawer that lists them beside their fully rendered contents, so you can read an archived document without unarchiving it. Unarchive moves the selected one back to the folder it was archived from and opens it (double-clicking an entry does the same). The archive itself is flat, so two documents of the same name from different folders can't both be archived. A document is archived exactly when its file is in `archive/`: move a file in or out by hand and MdView follows. `.mdview-archive.json` in the docs folder records each one's path (`archive/notes.md`), the folder it came from and when it was archived; entries written by older versions, as a bare file name, have their file moved into `archive/` automatically. A name can't be reused in the folder an archived document came from while it is archived, so unarchiving always has somewhere to go.
- **Bundled Typography**: Inter for the interface and body text, JetBrains Mono for code, shipped with the app and registered at startup — no system install, and code never silently falls back to a proportional face.
- **New Documents**: Ctrl+N opens an empty document at the top of the explorer; saving it writes the file into the folder picked in the explorer (the one the document you were reading is in, or the folder you chose *New document here* on), under a name not already taken there. Dismiss one with Ctrl+W or its right-click menu — if it has unsaved text you are asked to save, discard, or keep editing.

- **Delete**: Right-click a document in the explorer (or select it and press Del), or pick an entry in the archive drawer (its Delete button, right-click menu or the Delete key), to move the file to the system trash. It always asks first, and you can restore the file from the trash.
- **Stars**: Triple-click a document in the explorer, or right-click it and choose *Star*, to mark it with a star; the same again removes it. Stars are remembered between sessions and follow a document when it is renamed, moved or archived and brought back inside MdView.
- **Select Several Documents**: Ctrl+click documents in the explorer to pick them one by one, Shift+click for a range, or press Ctrl+A for all those showing; the open document stays open. Drag the selection to move them all, onto a folder or between two documents. Right-click it to star, unstar, archive or delete them all, or to copy their full paths as one comma-separated CSV row. Del and Ctrl+Shift+A in the explorer act on the whole selection too. Folders and never-saved documents are left out, and a click on any row goes back to selecting one.
- **Copy File Path**: Right-click a document in the explorer and choose *Copy file path* to put its full path on the clipboard.
- **Keyboard Shortcuts**: Press **Ctrl+/** (or the keyboard button beside the theme picker) for a panel listing every shortcut. **Ctrl+Q** quits, asking about unsaved edits first.
- **Images**: Images referenced by a relative path are loaded from `media/` at the project root — `![](diagram.png)`, or `![](../media/diagram.png)` as written from `docs/`, which other previewers understand too. Relative paths that lead anywhere else are not loaded.
- **Links Between Documents**: A link to another document in the open folder, such as `[setup](guides/setup.md#install)`, opens it in MdView at that heading. Other files open in their usual app.
- **Zoom**: **Ctrl++** and **Ctrl+-** (or Ctrl+wheel) zoom a document, and **Ctrl+0** puts it back to normal size. Each document's zoom is remembered, and follows it when it is renamed, moved, archived or brought back inside MdView.
- **UTF-8 Only**: Documents must be UTF-8. Saving keeps a file's Windows or Unix line endings, and its byte-order mark if it has one. Opening one in another encoding explains why it can't be shown and, when the encoding can be recognised (Windows-1252, Latin-1, UTF-16/32 with a byte-order mark), offers to convert the file in place, with a preview to check first.

## Installation & Setup

MdView needs Python 3.10 or newer. Clone the project, then follow the steps for your system from the project folder. If you move the folder later, run the installer again.

- **Linux**: [linux/README.md](linux/README.md)
- **Windows**: [windows/README.md](windows/README.md)

## Mermaid diagrams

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

## Usage
Open MdView from your app menu, or run it from the project folder:

```bash
./linux/run.sh        # Linux
windows\run.bat       # Windows
```

Give it a folder or Markdown files to open those instead, such as `./linux/run.sh docs`.
