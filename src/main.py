#!/usr/bin/env python3
"""Launcher for MdView. The application lives in the `mdview` package."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    from mdview.app import main
    main()
