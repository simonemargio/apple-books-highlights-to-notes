from __future__ import annotations

import logging
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .config import DEFAULT_ANNOTATIONS_DIR, DEFAULT_LIBRARY_DIR
from .models import Book, Highlight, HighlightStyle

log = logging.getLogger("apple_books_highlights.database")

# Apple Core Data/Cocoa reference epoch: 2001-01-01 00:00:00 UTC
CORE_DATA_EPOCH_OFFSET = 978307200

_CFI_NUMBER_RE = re.compile(r"\d+")


class AppleBooksError(Exception):
    """Base exception for Apple Books database operations."""


class DatabasePermissionError(AppleBooksError):
    """Raised when macOS privacy controls block access to Apple Books data."""


class DatabaseNotFoundError(AppleBooksError):
    """Raised when Apple Books SQLite database files cannot be found."""


class DatabaseQueryError(AppleBooksError):
    """Raised when querying Apple Books SQLite databases fails."""


def find_sqlite_file(directory: Path, label: str) -> Path:
    """Locate the primary .sqlite file inside an Apple Books directory.

    Uses Path.iterdir() instead of glob.glob() so macOS TCC PermissionError
    is surfaced clearly rather than silently returning an empty list.
    """
    if not directory.exists():
        raise DatabaseNotFoundError(
            f"{label} directory not found at {directory}. "
            "Make sure Apple Books has been opened on this Mac."
        )

    try:
        entries = list(directory.iterdir())
    except PermissionError as exc:
        raise DatabasePermissionError(
            f"Permission denied accessing {directory}.\n"
            "macOS protects Apple Books data. Grant Full Disk Access to your "
            "terminal app in:\n"
            "  System Settings -> Privacy & Security -> Full Disk Access\n"
            "Then restart your terminal and run the command again."
        ) from exc

    sqlite_files = [
        entry
        for entry in entries
        if entry.is_file() and entry.suffix == ".sqlite"
    ]
    if not sqlite_files:
        raise DatabaseNotFoundError(
            f"No .sqlite database file found in {directory} ({label})."
        )

    if len(sqlite_files) > 1:
        sqlite_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        log.warning(
            "Multiple %s databases found in %s; using most recent: %s",
            label,
            directory,
            sqlite_files[0].name,
        )

    return sqlite_files[0]


def discover_databases(
    annotations_db: Path | None = None,
    library_db: Path | None = None,
) -> tuple[Path, Path]:
    """Resolve both Apple Books SQLite database paths."""
    if annotations_db is not None:
        if not annotations_db.exists():
            raise DatabaseNotFoundError(f"Annotations database not found: {annotations_db}")
        resolved_annotations = annotations_db
    else:
        resolved_annotations = find_sqlite_file(DEFAULT_ANNOTATIONS_DIR, "AEAnnotation")

    if library_db is not None:
        if not library_db.exists():
            raise DatabaseNotFoundError(f"Library database not found: {library_db}")
        resolved_library = library_db
    else:
        resolved_library = find_sqlite_file(DEFAULT_LIBRARY_DIR, "BKLibrary")

    return resolved_annotations, resolved_library


def core_data_to_datetime(timestamp: float | int | None) -> datetime | None:
    """Convert an Apple Core Data timestamp (seconds since 2001-01-01 UTC)."""
    if timestamp is None:
        return None
    try:
        unix_ts = CORE_DATA_EPOCH_OFFSET + float(timestamp)
        return datetime.fromtimestamp(unix_ts, tz=timezone.utc).astimezone()
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def parse_cfi_sort_key(location: str | None) -> tuple[int, ...]:
    """Extract a numeric tuple from an EPUB CFI string for reading-order sorting.

    Example: 'epubcfi(/6/14[chap02]!/4/2/1:0,/4/2/1:45)' -> (6, 14, 4, 2, 1, 0)
    """
    if not location:
        return ()
    # For range CFIs like epubcfi(/6/14!/4/2,/1:0,/1:50), keep base + start offset.
    parts = location.split(",")
    prefix = parts[0] if len(parts) == 1 else f"{parts[0]}{parts[1]}"
    numbers = _CFI_NUMBER_RE.findall(prefix)
    return tuple(int(n) for n in numbers)


def _table_columns(
    cursor: sqlite3.Cursor,
    table_name: str,
    schema: str | None = None,
) -> set[str]:
    pragma = f"PRAGMA {schema}.table_info({table_name})" if schema else f"PRAGMA table_info({table_name})"
    cursor.execute(pragma)
    return {row[1] for row in cursor.fetchall()}


def _copy_sqlite_bundle(db_path: Path, dest_dir: Path, prefix: str) -> Path:
    """Copy a SQLite file along with optional -wal and -shm sidecar files."""
    dest_db = dest_dir / f"{prefix}.sqlite"
    shutil.copy2(db_path, dest_db)
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{db_path}{suffix}")
        if sidecar.exists():
            try:
                shutil.copy2(sidecar, Path(f"{dest_db}{suffix}"))
            except OSError:
                pass
    return dest_db


def _build_query(
    annotation_cols: set[str],
    library_cols: set[str],
) -> str:
    """Build a schema-resilient SELECT query across macOS Apple Books versions."""
    required_ann = {"ZANNOTATIONASSETID", "ZANNOTATIONSELECTEDTEXT"}
    required_lib = {"ZASSETID"}

    missing_ann = required_ann - annotation_cols
    missing_lib = required_lib - library_cols
    if missing_ann or missing_lib:
        raise DatabaseQueryError(
            f"Unsupported Apple Books schema. Missing columns: "
            f"ZAEANNOTATION={sorted(missing_ann)}, ZBKLIBRARYASSET={sorted(missing_lib)}"
        )

    def ann_col(name: str) -> str:
        return f"note.{name}" if name in annotation_cols else "NULL"

    def lib_col(name: str) -> str:
        return f"book.{name}" if name in library_cols else "NULL"

    def coalesce_lib_cols(candidates: tuple[str, ...], fallback: str) -> str:
        present = [f"book.{c}" for c in candidates if c in library_cols]
        if not present:
            return fallback
        if len(present) == 1:
            return present[0]
        return f"COALESCE({', '.join(present)})"

    title_expr = coalesce_lib_cols(("ZTITLE", "ZSORTTITLE"), "book.ZASSETID")
    author_expr = coalesce_lib_cols(("ZAUTHOR", "ZSORTAUTHOR"), "NULL")

    where_clauses = [
        "(TRIM(COALESCE(note.ZANNOTATIONSELECTEDTEXT, '')) != '' "
        + (
            "OR TRIM(COALESCE(note.ZANNOTATIONNOTE, '')) != '')"
            if "ZANNOTATIONNOTE" in annotation_cols
            else ")"
        )
    ]
    if "ZANNOTATIONDELETED" in annotation_cols:
        where_clauses.append("COALESCE(note.ZANNOTATIONDELETED, 0) = 0")

    where_sql = " AND ".join(where_clauses)

    return f"""
        SELECT
            book.ZASSETID,
            {title_expr} AS book_title,
            {author_expr} AS book_author,
            note.ZANNOTATIONSELECTEDTEXT,
            {ann_col("ZANNOTATIONNOTE")},
            {ann_col("ZANNOTATIONREPRESENTATIVETEXT")},
            {ann_col("ZFUTUREPROOFING5")},
            {ann_col("ZANNOTATIONSTYLE")},
            {ann_col("ZANNOTATIONLOCATION")},
            {ann_col("ZPLLOCATIONRANGESTART")},
            {ann_col("ZANNOTATIONCREATIONDATE")},
            {ann_col("ZANNOTATIONMODIFICATIONDATE")}
        FROM ZAEANNOTATION note
        JOIN library.ZBKLIBRARYASSET book
            ON note.ZANNOTATIONASSETID = book.ZASSETID
        WHERE {where_sql}
    """


def _execute_query(annotations_path: Path, library_path: Path) -> list[tuple]:
    uri = f"file:{annotations_path.resolve()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        with closing(conn.cursor()) as cursor:
            cursor.execute("ATTACH DATABASE ? AS library", (str(library_path.resolve()),))
            ann_cols = _table_columns(cursor, "ZAEANNOTATION")
            lib_cols = _table_columns(cursor, "ZBKLIBRARYASSET", schema="library")
            query = _build_query(ann_cols, lib_cols)
            cursor.execute(query)
            return cursor.fetchall()


def _highlight_sort_key(highlight: Highlight) -> tuple:
    cfi = parse_cfi_sort_key(highlight.location)
    has_cfi = 0 if cfi else 1
    range_start = highlight.location_range_start if highlight.location_range_start is not None else 0
    created_ts = highlight.created_at.timestamp() if highlight.created_at else 0.0
    return (has_cfi, cfi, range_start, created_ts)


def load_books(
    annotations_db: Path | None = None,
    library_db: Path | None = None,
) -> list[Book]:
    """Read books and their active highlights from Apple Books SQLite databases."""
    resolved_annotations, resolved_library = discover_databases(annotations_db, library_db)
    log.info("Reading annotations DB: %s", resolved_annotations)
    log.info("Reading library DB: %s", resolved_library)

    try:
        rows = _execute_query(resolved_annotations, resolved_library)
    except PermissionError as exc:
        raise DatabasePermissionError(
            f"Permission denied reading Apple Books database files.\n"
            "Grant Full Disk Access to your terminal app in:\n"
            "  System Settings -> Privacy & Security -> Full Disk Access"
        ) from exc
    except sqlite3.OperationalError as exc:
        # Fallback: copy DB + WAL/SHM to a temporary directory if Apple Books
        # has locked WAL files or the container directory is read-only.
        log.debug("Direct read-only open failed (%s); retrying on temporary copy", exc)
        try:
            with tempfile.TemporaryDirectory(prefix="apple_books_ro_") as tmp_dir:
                tmp = Path(tmp_dir)
                ann_copy = _copy_sqlite_bundle(resolved_annotations, tmp, "annotations")
                lib_copy = _copy_sqlite_bundle(resolved_library, tmp, "library")
                rows = _execute_query(ann_copy, lib_copy)
        except sqlite3.Error as retry_exc:
            raise DatabaseQueryError(f"Failed to query Apple Books databases: {retry_exc}") from retry_exc
    except sqlite3.Error as exc:
        raise DatabaseQueryError(f"Failed to query Apple Books databases: {exc}") from exc

    books_by_id: dict[str, Book] = {}

    for row in rows:
        (
            asset_id,
            title,
            author,
            selected_text,
            note_text,
            rep_text,
            chapter,
            style_raw,
            location,
            range_start,
            created_raw,
            modified_raw,
        ) = row

        asset_key = str(asset_id)
        clean_title = (title or "").strip() or f"Untitled ({asset_key})"
        clean_selected = (selected_text or "").strip()

        # If a user created a note without selected text, fall back to representative text.
        if not clean_selected and rep_text:
            clean_selected = str(rep_text).strip()

        if asset_key not in books_by_id:
            books_by_id[asset_key] = Book(
                asset_id=asset_key,
                title=clean_title,
                author=(author.strip() if isinstance(author, str) and author.strip() else None),
            )

        books_by_id[asset_key].highlights.append(
            Highlight(
                selected_text=clean_selected,
                note=note_text,
                representative_text=rep_text,
                chapter=chapter,
                style=HighlightStyle.from_raw(style_raw),
                location=location,
                location_range_start=range_start,
                created_at=core_data_to_datetime(created_raw),
                modified_at=core_data_to_datetime(modified_raw),
            )
        )

    books = sorted(books_by_id.values(), key=lambda b: b.title.casefold())
    for book in books:
        book.highlights.sort(key=_highlight_sort_key)

    log.info(
        "Loaded %d books with %d total highlights",
        len(books),
        sum(len(b.highlights) for b in books),
    )
    return books


def filter_books(books: list[Book], queries: list[str] | None) -> list[Book]:
    """Filter books by case-insensitive substring match against title or author."""
    if not queries:
        return books
    normalized = [q.strip().casefold() for q in queries if q.strip()]
    if not normalized:
        return books
    return [
        book
        for book in books
        if any(
            q in book.title.casefold() or q in book.display_author.casefold()
            for q in normalized
        )
    ]
