#!/usr/bin/env python3
"""Backwards-compatible entry point for Apple Books Highlights to Notes."""

from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from apple_books_highlights.cli import main

if __name__ == "__main__":
    main()
