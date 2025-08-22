# Apple Books highlights to notes
A simple tool to export and format your highlights from Apple Books, saving them directly to Apple Notes

## Why
Because Apple doesn't provide a simple way to export your highlights and notes from Apple Books to Apple Notes. This tool aims to fill that gap.

## How
The script uses the two SQLite databases located in:

```
Library/Containers/com.apple.iBooksX/Data/Documents/AEAnnotation
Library/Containers/com.apple.iBooksX/Data/Documents/BKLibrary
```

to extract the required information. Afterwards, this information is formatted and sent to Apple Notes via AppleScript

## Usage
Simply run in the `AppleBooksHighlightsToNotes` folder:

```
$ python3 apple_books_highlights_to_note.py
```

# Note
This tool was created some time ago for my personal and friends' use to quickly export my notes and highlights from Apple Books, so it may not be perfect. I decided to share it here on GitHub.

If you have suggestions or improvements, feel free to contribute!