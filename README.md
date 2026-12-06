# Apple Books Highlights to Notes

macOS CLI script to export your highlights and notes from **Apple Books** directly into **Apple Notes** or **Markdown** (e.g. Obsidian).

## Features

- **Zero external dependencies**: uses only the Python standard library (Python 3.10+).
- **Per book or single note export**: creates one Apple Note per book by default and updates existing notes instead of duplicating them (`--mode per-book`/`--mode single`, `--update`/`--no-update`).
- **Markdown export**: export clean `.md` files with YAML frontmatter (great for backups, Obsidian, or Notion) via `--markdown DIR`.
- **Rich Apple Books metadata**: preserves highlight colors, chapter headings, creation dates, and reading order (EPUB CFI sorting), while automatically excluding soft-deleted highlights.
- **Safe & reliable**: opens Apple Books SQLite databases in read only mode (with automatic temporary copy fallback if Apple Books is open) and passes HTML to AppleScript via UTF-8 temporary files so quotes, Unicode, emojis, and large libraries never break.
- **Interactive setup & CLI overrides**: supports any Apple Notes account (not just iCloud), saved cleanly in `~/.config/apple-books-highlights-to-notes/config.json`.

## Requirements

- **macOS** with Apple Books (and Apple Notes if exporting to Notes)
- **Python 3.10+**

Because macOS protects application data and inter app automation, you may need to grant two permissions to your terminal app (Terminal, iTerm2, VS Code, etc.):

1. **Full Disk Access**: to read Apple Books SQLite databases under `~/Library/Containers/com.apple.iBooksX/Data/Documents/`; open **System Settings → Privacy & Security → Full Disk Access** and enable your terminal app, then restart the terminal.
2. **Automation**: to create/update notes in Apple Notes; macOS will prompt you automatically the first time, or enable it under **System Settings → Privacy & Security → Automation → [Your Terminal] → Notes**.

## Installation

You can run the tool directly without installing anything, or install it locally as a CLI command:

```bash
# Option A: install editable CLI command
pip install -e .
apple-books-to-notes --help

# Option B: run as a Python module
python3 -m apple_books_highlights --help

# Option C: legacy script path
python3 AppleBooksHighlightsToNotes/apple_books_highlights_to_note.py
```

## Usage Examples

```bash
# Export one Apple Note per book (updates existing notes with the same title)
apple-books-to-notes

# Preview what will be exported without changing anything
apple-books-to-notes --dry-run

# List all books that have highlights
apple-books-to-notes --list-books

# Export only specific book(s) matching title or author
apple-books-to-notes --book "Dune" --book "Sapiens"

# Export everything into a single dated Apple Note
apple-books-to-notes --mode single

# Export to Markdown files without touching Apple Notes
apple-books-to-notes --markdown ./exports --dates

# Export to both Markdown and Apple Notes at once
apple-books-to-notes --markdown ./exports --notes

# Re select Apple Notes account and folder
apple-books-to-notes --reconfigure

# Override account/folder or customize formatting
apple-books-to-notes --account "iCloud" --folder "Books" --title-prefix "📚 " --no-colors
```

## How It Works

1. Reads the Apple Books SQLite databases (read-only) from `~/Library/Containers/com.apple.iBooksX/Data/Documents/AEAnnotation/*.sqlite` and `~/Library/Containers/com.apple.iBooksX/Data/Documents/BKLibrary/*.sqlite`
2. Dynamically inspects the table schema so it remains compatible across macOS versions, excludes deleted highlights (`ZANNOTATIONDELETED = 1`), and sorts highlights in reading order using EPUB CFI locations.
3. Formats each book cleanly as HTML (for Apple Notes via `osascript`) and/or Markdown.

## Configuration & Logs

- Saved configuration: `~/.config/apple-books-highlights-to-notes/config.json` (override with `--config PATH`)
- Log file: `~/.config/apple-books-highlights-to-notes/app.log` (use `-v` / `--verbose` to also print logs to the terminal)

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

# More

If you have suggestions or improvements, feel free to contribute!
