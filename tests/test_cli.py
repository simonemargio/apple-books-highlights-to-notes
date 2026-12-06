from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from apple_books_highlights.cli import prompt_choice, run
from tests.test_database import create_sample_databases


class CliTests(unittest.TestCase):
    def test_prompt_choice_by_number_and_name_with_retry(self) -> None:
        answers = iter(["invalid", "2"])
        output: list[str] = []
        choice = prompt_choice(
            ["iCloud", "On My Mac"],
            "Pick one:",
            input_fn=lambda _: next(answers),
            output_fn=output.append,
        )
        self.assertEqual(choice, "On My Mac")
        self.assertTrue(any("not in the list" in line for line in output))

        choice_by_name = prompt_choice(
            ["iCloud", "On My Mac"],
            "Pick one:",
            input_fn=lambda _: "icloud",
            output_fn=lambda _: None,
        )
        self.assertEqual(choice_by_name, "iCloud")

    def test_cli_list_books(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ann_db, lib_db = create_sample_databases(Path(tmp))
            lines: list[str] = []
            code = run(
                [
                    "--annotations-db",
                    str(ann_db),
                    "--library-db",
                    str(lib_db),
                    "--list-books",
                ],
                output_fn=lines.append,
            )

        self.assertEqual(code, 0)
        joined = "\n".join(lines)
        self.assertIn("Found 3 books with 4 highlights", joined)
        self.assertIn("The Pragmatic Programmer", joined)

    def test_cli_markdown_export_per_book_handles_duplicate_titles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ann_db, lib_db = create_sample_databases(base)
            md_dir = base / "md_out"
            lines: list[str] = []
            code = run(
                [
                    "--annotations-db",
                    str(ann_db),
                    "--library-db",
                    str(lib_db),
                    "--markdown",
                    str(md_dir),
                    "--dates",
                ],
                output_fn=lines.append,
            )

            self.assertEqual(code, 0)
            written_files = sorted(p.name for p in md_dir.glob("*.md"))
            self.assertEqual(
                written_files,
                [
                    "The Pragmatic Programmer.md",
                    "Untitled PDF-2.md",
                    "Untitled PDF.md",
                ],
            )
            content = (md_dir / "The Pragmatic Programmer.md").read_text(encoding="utf-8")
            self.assertIn("Care about your craft.", content)
            self.assertNotIn("Deleted highlight", content)

    def test_cli_notes_export_interactive_and_upsert(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ann_db, lib_db = create_sample_databases(base)
            cfg_path = base / "config.json"
            answers = iter(["2", "1"])  # Account #2 ("On My Mac"), Folder #1 ("Books")
            lines: list[str] = []

            with (
                patch("apple_books_highlights.cli.list_accounts", return_value=["iCloud", "On My Mac"]),
                patch("apple_books_highlights.cli.list_folders", return_value=["Books", "Notes"]) as mock_folders,
                patch("apple_books_highlights.cli.upsert_note", side_effect=["created", "updated", "created"]) as mock_upsert,
            ):
                code = run(
                    [
                        "--annotations-db",
                        str(ann_db),
                        "--library-db",
                        str(lib_db),
                        "--config",
                        str(cfg_path),
                    ],
                    input_fn=lambda _: next(answers),
                    output_fn=lines.append,
                )

            self.assertEqual(code, 0)
            mock_folders.assert_called_once_with("On My Mac")
            self.assertEqual(mock_upsert.call_count, 3)
            self.assertTrue(cfg_path.exists())
            self.assertIn("2 created, 1 updated", "\n".join(lines))

    def test_cli_single_mode_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ann_db, lib_db = create_sample_databases(base)
            lines: list[str] = []
            code = run(
                [
                    "--annotations-db",
                    str(ann_db),
                    "--library-db",
                    str(lib_db),
                    "--mode",
                    "single",
                    "--account",
                    "iCloud",
                    "--folder",
                    "Books",
                    "--dry-run",
                ],
                output_fn=lines.append,
            )

        self.assertEqual(code, 0)
        joined = "\n".join(lines)
        self.assertIn("[dry-run] Would export single Apple Note", joined)
        self.assertIn("Dry run complete: 3 books, 4 highlights.", joined)

    def test_legacy_launcher_runs_help(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        launcher = repo_root / "AppleBooksHighlightsToNotes" / "apple_books_highlights_to_note.py"
        result = subprocess.run(
            [sys.executable, str(launcher), "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("apple-books-to-notes", result.stdout)


if __name__ == "__main__":
    unittest.main()
