# MdView - Modern Markdown Viewer

A premium, theme-aware Markdown viewer built with Python and PyQt6. Designed for speed, aesthetics, and a seamless documentation experience.

## ✨ Features
- **Adaptive Dark Mode**: Automatically follows system theme or manual override (Light/Dark/System).
- **Persistent Settings**: Remembers your theme, the order of your tabs, and the last file you opened.
- **Draggable Tabs**: Reorder your documentation tabs on the fly.
- **Premium Styling**: Syntax highlighting for code blocks, clean typography, and professional UI components.
- **VS Code Integration**: Edit your docs instantly with the "Edit in VS Code" shortcut.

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
- `src/main.py`: The core application logic.
- `docs/`: Your markdown files reside here.
- `logo.svg`: Premium application icon.
- `MdView.desktop`: Ubuntu desktop entry configuration.
