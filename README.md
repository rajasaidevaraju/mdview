# Markdown Viewer

A simple Python application to view Markdown files in tabs, similar to a web browser.

## Features
- Tabbed interface to view multiple files at once.
- Renders Markdown as HTML with support for tables and code highlighting.
- Watcher-friendly (reloads on restart).

## Setup
The application uses a local virtual environment (`venv`).

## Desktop Launcher
The app is integrated with the Ubuntu launcher. You can find it by searching for **MdView** in your applications menu.

Alternatively, you can run:
```bash
./run.sh
```

By default, it looks for a `docs` folder in the current directory.
You can also specify a custom path:

```bash
./run.sh /path/to/your/docs
```
