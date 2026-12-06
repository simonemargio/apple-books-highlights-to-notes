from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from . import __version__
from .config import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_LOG_PATH,
    configure_logging,
    load_config,
    save_config,
)
from .database import AppleBooksError, filter_books, load_books
from .formatter import (
    FormatOptions,
    format_book_html,
    format_book_markdown,
    format_book_title,
    format_combined_html,
    format_combined_markdown,
    sanitize_filename,
)
from .models import AppConfig, Book, ExportSummary
from .notes import AppleScriptError, list_accounts, list_folders, upsert_note

log = logging.getLogger("apple_books_highlights.cli")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apple-books-to-notes",
        description=(
            "Export highlights and notes from Apple Books to Apple Notes "
            "or Markdown files."
        ),
    )

    mode_group = parser.add_argument_group("Output & Mode")
    mode_group.add_argument(
        "--mode",
        choices=("per-book", "single"),
        default="per-book",
        help="Create one note/file per book (default) or a single combined export.",
    )
    mode_group.add_argument(
        "--update",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Update existing Apple Notes with the same title instead of duplicating (default: enabled).",
    )
    mode_group.add_argument(
        "--markdown",
        type=Path,
        metavar="DIR",
        help="Export Markdown files to DIR (skips Apple Notes unless --notes is also passed).",
    )
    mode_group.add_argument(
        "--notes",
        action="store_true",
        help="Also export to Apple Notes when --markdown is used.",
    )
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be exported without modifying Apple Notes or writing files.",
    )

    filter_group = parser.add_argument_group("Filtering & Formatting")
    filter_group.add_argument(
        "--book",
        action="append",
        dest="books",
        metavar="QUERY",
        help="Filter books by title or author substring (case-insensitive, repeatable).",
    )
    filter_group.add_argument(
        "--list-books",
        action="store_true",
        help="List all Apple Books with highlights and exit.",
    )
    filter_group.add_argument(
        "--colors",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Include highlight color indicators (default: enabled).",
    )
    filter_group.add_argument(
        "--dates",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Include highlight creation dates (default: disabled).",
    )
    filter_group.add_argument(
        "--chapters",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Group highlights by chapter heading when available (default: enabled).",
    )
    filter_group.add_argument(
        "--title-prefix",
        default="",
        help="Optional prefix for generated book note titles (e.g. 'Books - ').",
    )

    cfg_group = parser.add_argument_group("Configuration & Paths")
    cfg_group.add_argument(
        "--account",
        help="Apple Notes account name (overrides saved configuration).",
    )
    cfg_group.add_argument(
        "--folder",
        help="Apple Notes folder name (overrides saved configuration).",
    )
    cfg_group.add_argument(
        "--reconfigure",
        action="store_true",
        help="Re-run interactive Apple Notes account and folder setup.",
    )
    cfg_group.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help=f"Path to JSON configuration file (default: {DEFAULT_CONFIG_PATH}).",
    )
    cfg_group.add_argument(
        "--annotations-db",
        type=Path,
        help="Custom path to AEAnnotation .sqlite database.",
    )
    cfg_group.add_argument(
        "--library-db",
        type=Path,
        help="Custom path to BKLibrary .sqlite database.",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print detailed logs to the terminal.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def prompt_choice(
    items: Sequence[str],
    prompt_header: str,
    *,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> str:
    """Prompt the user to pick an item by number or name (case-insensitive)."""
    if not items:
        raise ValueError("No options available to select.")

    output_fn(prompt_header)
    for idx, item in enumerate(items, start=1):
        output_fn(f"  {idx}. {item}")

    lookup = {item.casefold(): item for item in items}

    while True:
        raw = input_fn("Enter number or name: ").strip()
        if not raw:
            output_fn("Please enter a value from the list above.")
            continue

        if raw.isdigit():
            index = int(raw)
            if 1 <= index <= len(items):
                return items[index - 1]

        matched = lookup.get(raw.casefold())
        if matched is not None:
            return matched

        output_fn(f"'{raw}' is not in the list. Try again.")


def resolve_notes_config(
    args: argparse.Namespace,
    *,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> AppConfig:
    """Resolve Apple Notes account & folder from CLI flags, config file, or interactive prompt."""
    saved = None if args.reconfigure else load_config(args.config)

    account = args.account or (saved.account if saved else None)
    folder = args.folder or (saved.folder if saved else None)

    need_save = False

    if not account:
        accounts = list_accounts()
        if not accounts:
            raise AppleScriptError(
                "No Apple Notes accounts were found. Open Apple Notes at least once and try again."
            )
        account = prompt_choice(
            accounts,
            "\nSelect the Apple Notes account to save highlights into:",
            input_fn=input_fn,
            output_fn=output_fn,
        )
        need_save = True

    if not folder:
        folders = list_folders(account)
        if not folders:
            raise AppleScriptError(
                f"No folders found in Apple Notes account '{account}'."
            )
        folder = prompt_choice(
            folders,
            f"\nSelect the folder inside '{account}' to save highlights into:",
            input_fn=input_fn,
            output_fn=output_fn,
        )
        need_save = True

    cfg = AppConfig(account=account, folder=folder)
    if need_save and not args.dry_run:
        save_config(cfg, args.config)
        log.info("Saved configuration to %s", args.config)

    return cfg


def _unique_markdown_path(output_dir: Path, stem: str, used_stems: set[str]) -> Path:
    candidate = stem
    counter = 2
    while candidate.casefold() in used_stems:
        candidate = f"{stem}-{counter}"
        counter += 1
    used_stems.add(candidate.casefold())
    return output_dir / f"{candidate}.md"


def export_to_markdown(
    books: Sequence[Book],
    output_dir: Path,
    *,
    mode: str,
    options: FormatOptions,
    dry_run: bool,
    today: datetime | None = None,
    output_fn: Callable[[str], None] = print,
) -> int:
    """Write highlights as Markdown files (per-book or combined)."""
    now = today or datetime.now()
    if not dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    if mode == "single":
        title = f"{options.title_prefix}Apple Books Highlights ({now.strftime('%Y-%m-%d')})"
        file_path = output_dir / f"Apple-Books-{now.strftime('%Y-%m-%d')}.md"
        if dry_run:
            output_fn(f"[dry-run] Would write Markdown file: {file_path}")
        else:
            content = format_combined_markdown(books, title, options, exported_on=now)
            file_path.write_text(content, encoding="utf-8")
            log.info("Wrote Markdown file: %s", file_path)
        return 1

    used_stems: set[str] = set()
    for book in books:
        stem = sanitize_filename(format_book_title(book, options))
        file_path = _unique_markdown_path(output_dir, stem, used_stems)
        if dry_run:
            output_fn(
                f"[dry-run] Would write Markdown file: {file_path} "
                f"({len(book.highlights)} highlights)"
            )
        else:
            content = format_book_markdown(book, options, exported_on=now)
            file_path.write_text(content, encoding="utf-8")
            log.info("Wrote Markdown file: %s", file_path)
        written += 1

    return written


def export_to_notes(
    books: Sequence[Book],
    config: AppConfig,
    *,
    mode: str,
    update_existing: bool,
    options: FormatOptions,
    dry_run: bool,
    today: datetime | None = None,
    output_fn: Callable[[str], None] = print,
) -> tuple[int, int]:
    """Export highlights to Apple Notes. Returns (created_count, updated_count)."""
    now = today or datetime.now()
    created = 0
    updated = 0

    if mode == "single":
        title = f"{options.title_prefix}Apple-Books-{now.strftime('%Y-%m-%d')}"
        if dry_run:
            output_fn(
                f"[dry-run] Would export single Apple Note '{title}' "
                f"to {config.account}/{config.folder} ({len(books)} books)"
            )
            return 0, 0
        body = format_combined_html(books, title, options)
        status = upsert_note(
            config.account,
            config.folder,
            title,
            body,
            update_existing=update_existing,
        )
        if status == "updated":
            updated += 1
        else:
            created += 1
        return created, updated

    for book in books:
        title = format_book_title(book, options)
        if dry_run:
            output_fn(
                f"[dry-run] Would export Apple Note '{title}' "
                f"to {config.account}/{config.folder} ({len(book.highlights)} highlights)"
            )
            continue

        body = format_book_html(book, options, title=title)
        status = upsert_note(
            config.account,
            config.folder,
            title,
            body,
            update_existing=update_existing,
        )
        if status == "updated":
            updated += 1
        else:
            created += 1

    return created, updated


def run(
    argv: Sequence[str] | None = None,
    *,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
    error_fn: Callable[[str], None] | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    err = error_fn or (lambda msg: print(msg, file=sys.stderr))

    log_path = None if args.dry_run else DEFAULT_LOG_PATH
    configure_logging(verbose=args.verbose, log_path=log_path)

    try:
        books = load_books(
            annotations_db=args.annotations_db,
            library_db=args.library_db,
        )
        books = filter_books(books, args.books)

        if not books:
            if args.books:
                output_fn("No books matched the provided --book filter(s).")
            else:
                output_fn("No highlights found in Apple Books.")
            return 0

        if args.list_books:
            total = sum(len(b.highlights) for b in books)
            output_fn(f"Found {len(books)} books with {total} highlights:\n")
            for idx, book in enumerate(books, start=1):
                count = len(book.highlights)
                label = "highlight" if count == 1 else "highlights"
                output_fn(f"  {idx:>2}. {book.title} — {book.display_author} ({count} {label})")
            return 0

        options = FormatOptions(
            include_colors=args.colors,
            include_dates=args.dates,
            include_chapters=args.chapters,
            title_prefix=args.title_prefix,
        )

        do_markdown = args.markdown is not None
        do_notes = args.notes or not do_markdown

        summary = ExportSummary(
            books_processed=len(books),
            highlights_exported=sum(len(b.highlights) for b in books),
        )

        if do_markdown and args.markdown is not None:
            summary.markdown_files_written = export_to_markdown(
                books,
                args.markdown,
                mode=args.mode,
                options=options,
                dry_run=args.dry_run,
                output_fn=output_fn,
            )

        if do_notes:
            notes_cfg = resolve_notes_config(
                args,
                input_fn=input_fn,
                output_fn=output_fn,
            )
            created, updated = export_to_notes(
                books,
                notes_cfg,
                mode=args.mode,
                update_existing=args.update,
                options=options,
                dry_run=args.dry_run,
                output_fn=output_fn,
            )
            summary.notes_created = created
            summary.notes_updated = updated

        if args.dry_run:
            output_fn(
                f"\nDry run complete: {summary.books_processed} books, "
                f"{summary.highlights_exported} highlights."
            )
        else:
            parts = [
                f"{summary.books_processed} books",
                f"{summary.highlights_exported} highlights",
            ]
            if do_notes:
                parts.append(
                    f"Apple Notes: {summary.notes_created} created, {summary.notes_updated} updated"
                )
            if do_markdown:
                parts.append(f"Markdown: {summary.markdown_files_written} files written")
            output_fn(f"Done (▰˘◡˘▰)  {' | '.join(parts)}")

        return 0

    except KeyboardInterrupt:
        err("\nCancelled by user.")
        return 130
    except (AppleBooksError, AppleScriptError) as exc:
        log.error("%s", exc)
        err(f"Error: {exc}")
        return 1


def main() -> None:
    raise SystemExit(run())
