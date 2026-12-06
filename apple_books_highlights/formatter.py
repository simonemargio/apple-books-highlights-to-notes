from __future__ import annotations

import html
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from .models import Book, Highlight


@dataclass(frozen=True)
class FormatOptions:
    include_colors: bool = True
    include_dates: bool = False
    include_chapters: bool = True
    title_prefix: str = ""


def _escape_html_multiline(text: str) -> str:
    return html.escape(text, quote=True).replace("\r\n", "\n").replace("\n", "<br>")


def _format_date(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%d")


def format_book_title(book: Book, options: FormatOptions) -> str:
    return f"{options.title_prefix}{book.title}"


def _format_highlight_meta(highlight: Highlight, options: FormatOptions) -> str:
    parts: list[str] = []
    if options.include_colors and highlight.style is not None:
        parts.append(highlight.style.indicator)
    if options.include_dates:
        date_str = _format_date(highlight.created_at)
        if date_str:
            parts.append(date_str)
    return " ".join(parts)


def _render_book_highlights_html(book: Book, options: FormatOptions) -> list[str]:
    parts: list[str] = []
    current_chapter: str | None = None

    for highlight in book.highlights:
        chapter = highlight.clean_chapter
        if options.include_chapters and chapter and chapter != current_chapter:
            parts.append(f"<h3>{html.escape(chapter)}</h3>")
            current_chapter = chapter

        meta = _format_highlight_meta(highlight, options)
        meta_prefix = f"{html.escape(meta)} " if meta else ""

        if highlight.selected_text:
            quote_html = _escape_html_multiline(highlight.selected_text)
            parts.append(f"<p>{meta_prefix}<i>&ldquo;{quote_html}&rdquo;</i></p>")
        elif meta_prefix:
            parts.append(f"<p>{meta_prefix}</p>")

        note = highlight.clean_note
        if note:
            note_html = _escape_html_multiline(note)
            parts.append(f"<p><b>Note:</b> {note_html}</p>")

        parts.append("<br>")

    return parts


def format_book_html(
    book: Book,
    options: FormatOptions = FormatOptions(),
    *,
    title: str | None = None,
) -> str:
    """Format a single book and its highlights as clean HTML for Apple Notes.

    Starts with an <h1> title so Apple Notes uses it as the note's name.
    """
    note_title = title if title is not None else format_book_title(book, options)
    count = len(book.highlights)
    count_label = "highlight" if count == 1 else "highlights"

    parts = [
        f"<h1>{html.escape(note_title)}</h1>",
        f"<p><b>{html.escape(book.display_author)}</b> &middot; {count} {count_label}</p>",
        "<hr>",
    ]
    parts.extend(_render_book_highlights_html(book, options))
    return "\n".join(parts)


def format_combined_html(
    books: Sequence[Book],
    title: str,
    options: FormatOptions = FormatOptions(),
) -> str:
    """Format multiple books into a single Apple Notes HTML document."""
    total_highlights = sum(len(b.highlights) for b in books)
    parts = [
        f"<h1>{html.escape(title)}</h1>",
        f"<p>{len(books)} books &middot; {total_highlights} highlights</p>",
        "<hr>",
    ]

    for idx, book in enumerate(books):
        if idx > 0:
            parts.append("<hr>")
        count = len(book.highlights)
        count_label = "highlight" if count == 1 else "highlights"
        parts.append(f"<h2>{html.escape(book.title)}</h2>")
        parts.append(
            f"<p><b>{html.escape(book.display_author)}</b> &middot; {count} {count_label}</p>"
        )
        parts.extend(_render_book_highlights_html(book, options))

    return "\n".join(parts)


def _yaml_escape(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _render_book_highlights_markdown(book: Book, options: FormatOptions) -> list[str]:
    lines: list[str] = []
    current_chapter: str | None = None

    for highlight in book.highlights:
        chapter = highlight.clean_chapter
        if options.include_chapters and chapter and chapter != current_chapter:
            lines.append(f"## {chapter}")
            lines.append("")
            current_chapter = chapter

        meta_parts: list[str] = []
        if options.include_colors and highlight.style is not None:
            meta_parts.append(f"{highlight.style.indicator} {highlight.style.label}")
        if options.include_dates:
            date_str = _format_date(highlight.created_at)
            if date_str:
                meta_parts.append(date_str)

        if highlight.selected_text:
            quote_lines = highlight.selected_text.replace("\r\n", "\n").splitlines()
            for qline in quote_lines:
                lines.append(f"> {qline}" if qline.strip() else ">")
            if meta_parts:
                lines.append(f"> — *{' · '.join(meta_parts)}*")
            lines.append("")
        elif meta_parts:
            lines.append(f"*{' · '.join(meta_parts)}*")
            lines.append("")

        note = highlight.clean_note
        if note:
            lines.append(f"**Note:** {note}")
            lines.append("")

    return lines


def format_book_markdown(
    book: Book,
    options: FormatOptions = FormatOptions(),
    *,
    exported_on: datetime | None = None,
) -> str:
    """Format a single book as Markdown with YAML frontmatter."""
    export_date = (exported_on or datetime.now()).strftime("%Y-%m-%d")
    lines = [
        "---",
        f"title: {_yaml_escape(book.title)}",
        f"author: {_yaml_escape(book.display_author)}",
        f"highlights: {len(book.highlights)}",
        f"exported: {export_date}",
        "source: Apple Books",
        "---",
        "",
        f"# {format_book_title(book, options)}",
        "",
        f"*{book.display_author}*",
        "",
    ]
    lines.extend(_render_book_highlights_markdown(book, options))
    return "\n".join(lines).rstrip() + "\n"


def format_combined_markdown(
    books: Sequence[Book],
    title: str,
    options: FormatOptions = FormatOptions(),
    *,
    exported_on: datetime | None = None,
) -> str:
    """Format multiple books into a single Markdown document."""
    export_date = (exported_on or datetime.now()).strftime("%Y-%m-%d")
    total_highlights = sum(len(b.highlights) for b in books)
    lines = [
        "---",
        f"title: {_yaml_escape(title)}",
        f"books: {len(books)}",
        f"highlights: {total_highlights}",
        f"exported: {export_date}",
        "source: Apple Books",
        "---",
        "",
        f"# {title}",
        "",
    ]

    for idx, book in enumerate(books):
        if idx > 0:
            lines.append("---")
            lines.append("")
        lines.append(f"## {book.title}")
        lines.append("")
        lines.append(f"*{book.display_author}* · {len(book.highlights)} highlights")
        lines.append("")
        # Shift chapter headings down to ### in combined view
        book_lines = _render_book_highlights_markdown(book, options)
        for bline in book_lines:
            if bline.startswith("## "):
                lines.append("#" + bline)
            else:
                lines.append(bline)

    return "\n".join(lines).rstrip() + "\n"


_INVALID_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_WHITESPACE_RE = re.compile(r"\s+")


def sanitize_filename(name: str, max_length: int = 120) -> str:
    """Convert a book title into a safe, clean filename stem."""
    cleaned = _INVALID_FILENAME_CHARS_RE.sub("-", name)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip(" .-")
    if not cleaned:
        cleaned = "untitled"
    return cleaned[:max_length].rstrip(" .-") or "untitled"
