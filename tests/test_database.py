from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from apple_books_highlights.database import (
    DatabaseNotFoundError,
    DatabasePermissionError,
    core_data_to_datetime,
    filter_books,
    find_sqlite_file,
    load_books,
    parse_cfi_sort_key,
)
from apple_books_highlights.models import HighlightStyle


def create_sample_databases(base_dir: Path) -> tuple[Path, Path]:
    ann_db = base_dir / "AEAnnotation_test.sqlite"
    lib_db = base_dir / "BKLibrary_test.sqlite"

    with closing(sqlite3.connect(lib_db)) as conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE ZBKLIBRARYASSET (
                    ZASSETID TEXT,
                    ZTITLE TEXT,
                    ZSORTTITLE TEXT,
                    ZAUTHOR TEXT
                )
                """
            )
            conn.executemany(
                "INSERT INTO ZBKLIBRARYASSET VALUES (?, ?, ?, ?)",
                [
                    ("book-1", "The Pragmatic Programmer", "Pragmatic Programmer, The", "Andy Hunt"),
                    ("book-2", "Untitled PDF", None, None),
                    ("book-3", "Untitled PDF", None, "Second Author"),
                ],
            )

    with closing(sqlite3.connect(ann_db)) as conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE ZAEANNOTATION (
                    ZANNOTATIONASSETID TEXT,
                    ZANNOTATIONSELECTEDTEXT TEXT,
                    ZANNOTATIONREPRESENTATIVETEXT TEXT,
                    ZANNOTATIONNOTE TEXT,
                    ZANNOTATIONDELETED INTEGER,
                    ZANNOTATIONSTYLE INTEGER,
                    ZFUTUREPROOFING5 TEXT,
                    ZANNOTATIONLOCATION TEXT,
                    ZPLLOCATIONRANGESTART INTEGER,
                    ZANNOTATIONCREATIONDATE REAL,
                    ZANNOTATIONMODIFICATIONDATE REAL
                )
                """
            )
            conn.executemany(
                "INSERT INTO ZAEANNOTATION VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    # Later chapter inserted first to verify CFI sorting
                    (
                        "book-1",
                        'Don\'t repeat yourself ("DRY").',
                        None,
                        "Core principle",
                        0,
                        3,  # Yellow
                        "Chapter 2",
                        "epubcfi(/6/14[ch2]!/4/2/1:0,/4/2/1:30)",
                        0,
                        700000000.0,
                        700000100.0,
                    ),
                    # Earlier chapter inserted second
                    (
                        "book-1",
                        "Care about your craft.",
                        None,
                        None,
                        0,
                        2,  # Blue
                        "Chapter 1",
                        "epubcfi(/6/8[ch1]!/4/10/1:0,/4/10/1:22)",
                        0,
                        700000200.0,
                        700000200.0,
                    ),
                    # Soft-deleted highlight must be excluded!
                    (
                        "book-1",
                        "Deleted highlight should never appear.",
                        None,
                        "Deleted note",
                        1,
                        3,
                        "Chapter 1",
                        "epubcfi(/6/8[ch1]!/4/2/1:0)",
                        0,
                        700000050.0,
                        700000050.0,
                    ),
                    # Book 2: no author, note with representative text fallback
                    (
                        "book-2",
                        "",
                        "Fallback representative excerpt",
                        "Remember this diagram",
                        0,
                        1,  # Green
                        None,
                        None,
                        50,
                        700000300.0,
                        None,
                    ),
                    # Book 3: same title as book-2 but distinct ZASSETID
                    (
                        "book-3",
                        "Highlight in second PDF <with & special chars>",
                        None,
                        None,
                        0,
                        4,  # Pink
                        None,
                        None,
                        10,
                        700000400.0,
                        None,
                    ),
                ],
            )

    return ann_db, lib_db


class DatabaseTests(unittest.TestCase):
    def test_load_books_excludes_deleted_uses_ztitle_and_sorts_by_cfi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ann_db, lib_db = create_sample_databases(Path(tmp))
            books = load_books(annotations_db=ann_db, library_db=lib_db)

        self.assertEqual(len(books), 3)
        pragmatic = next(b for b in books if b.asset_id == "book-1")
        self.assertEqual(pragmatic.title, "The Pragmatic Programmer")
        self.assertEqual(pragmatic.display_author, "Andy Hunt")
        # Deleted highlight excluded
        self.assertEqual(len(pragmatic.highlights), 2)
        # Chapter 1 (/6/8) sorted before Chapter 2 (/6/14)
        self.assertEqual(pragmatic.highlights[0].selected_text, "Care about your craft.")
        self.assertEqual(pragmatic.highlights[0].style, HighlightStyle.BLUE)
        self.assertEqual(pragmatic.highlights[0].clean_chapter, "Chapter 1")
        self.assertEqual(
            pragmatic.highlights[1].selected_text,
            'Don\'t repeat yourself ("DRY").',
        )
        self.assertEqual(pragmatic.highlights[1].style, HighlightStyle.YELLOW)
        self.assertEqual(pragmatic.highlights[1].clean_note, "Core principle")

    def test_distinct_asset_ids_with_same_title_do_not_merge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ann_db, lib_db = create_sample_databases(Path(tmp))
            books = load_books(annotations_db=ann_db, library_db=lib_db)

        untitled = [b for b in books if b.title == "Untitled PDF"]
        self.assertEqual(len(untitled), 2)
        authors = {b.display_author for b in untitled}
        self.assertEqual(authors, {"Unknown Author", "Second Author"})

        book2 = next(b for b in untitled if b.asset_id == "book-2")
        self.assertEqual(book2.highlights[0].selected_text, "Fallback representative excerpt")
        self.assertEqual(book2.highlights[0].clean_note, "Remember this diagram")

    def test_minimal_legacy_schema_is_supported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ann_db = base / "ann.sqlite"
            lib_db = base / "lib.sqlite"
            with closing(sqlite3.connect(lib_db)) as conn:
                with conn:
                    conn.execute("CREATE TABLE ZBKLIBRARYASSET (ZASSETID TEXT, ZSORTTITLE TEXT)")
                    conn.execute("INSERT INTO ZBKLIBRARYASSET VALUES ('id1', 'Legacy Book')")
            with closing(sqlite3.connect(ann_db)) as conn:
                with conn:
                    conn.execute(
                        "CREATE TABLE ZAEANNOTATION (ZANNOTATIONASSETID TEXT, ZANNOTATIONSELECTEDTEXT TEXT)"
                    )
                    conn.execute("INSERT INTO ZAEANNOTATION VALUES ('id1', 'Legacy highlight')")

            books = load_books(annotations_db=ann_db, library_db=lib_db)

        self.assertEqual(len(books), 1)
        self.assertEqual(books[0].title, "Legacy Book")
        self.assertEqual(books[0].display_author, "Unknown Author")
        self.assertEqual(books[0].highlights[0].selected_text, "Legacy highlight")

    def test_parse_cfi_sort_key(self) -> None:
        self.assertEqual(
            parse_cfi_sort_key("epubcfi(/6/8[chap1]!/4/10/1:0,/4/10/1:22)"),
            (6, 8, 1, 4, 10, 1, 0, 4, 10, 1, 22),
        )
        self.assertLess(
            parse_cfi_sort_key("epubcfi(/6/8!/4/2/1:0)"),
            parse_cfi_sort_key("epubcfi(/6/14!/4/2/1:0)"),
        )
        self.assertEqual(parse_cfi_sort_key(None), ())

    def test_core_data_to_datetime(self) -> None:
        dt = core_data_to_datetime(0)
        self.assertIsNotNone(dt)
        assert dt is not None
        self.assertEqual(dt.utctimetuple()[:3], (2001, 1, 1))
        self.assertIsNone(core_data_to_datetime(None))

    def test_find_sqlite_file_permission_error_is_surfaced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with patch.object(Path, "iterdir", side_effect=PermissionError("Operation not permitted")):
                with self.assertRaises(DatabasePermissionError) as ctx:
                    find_sqlite_file(directory, "AEAnnotation")
            self.assertIn("Full Disk Access", str(ctx.exception))

    def test_find_sqlite_file_missing_directory_and_newest_selection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with self.assertRaises(DatabaseNotFoundError):
                find_sqlite_file(base / "does_not_exist", "BKLibrary")

            older = base / "old.sqlite"
            newer = base / "new.sqlite"
            older.write_bytes(b"old")
            newer.write_bytes(b"new")
            import os

            os.utime(older, (1000, 1000))
            os.utime(newer, (2000, 2000))
            self.assertEqual(find_sqlite_file(base, "BKLibrary"), newer)

    def test_filter_books_by_title_or_author(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ann_db, lib_db = create_sample_databases(Path(tmp))
            books = load_books(annotations_db=ann_db, library_db=lib_db)

        self.assertEqual(len(filter_books(books, ["pragmatic"])), 1)
        self.assertEqual(len(filter_books(books, ["second author"])), 1)
        self.assertEqual(len(filter_books(books, ["nonexistent"])), 0)
        self.assertEqual(len(filter_books(books, None)), 3)


if __name__ == "__main__":
    unittest.main()
