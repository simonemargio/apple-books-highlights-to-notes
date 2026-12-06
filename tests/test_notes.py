from __future__ import annotations

import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from apple_books_highlights.notes import (
    AppleScriptError,
    list_accounts,
    list_folders,
    run_applescript,
    upsert_note,
)


class NotesAppleScriptTests(unittest.TestCase):
    def test_list_accounts_preserves_commas_in_names(self) -> None:
        completed = subprocess.CompletedProcess(
            args=["osascript", "-"],
            returncode=0,
            stdout="iCloud\nWork, Inc.\nOn My Mac\n",
            stderr="",
        )
        with patch("apple_books_highlights.notes.subprocess.run", return_value=completed):
            accounts = list_accounts()

        self.assertEqual(accounts, ["iCloud", "Work, Inc.", "On My Mac"])

    def test_list_folders_passes_selected_account_argument(self) -> None:
        completed = subprocess.CompletedProcess(
            args=["osascript", "-", "On My Mac"],
            returncode=0,
            stdout="Books, Highlights\nPersonal\n",
            stderr="",
        )
        with patch("apple_books_highlights.notes.subprocess.run", return_value=completed) as mock_run:
            folders = list_folders("On My Mac")

        self.assertEqual(folders, ["Books, Highlights", "Personal"])
        cmd = mock_run.call_args.args[0]
        self.assertEqual(cmd, ["osascript", "-", "On My Mac"])

    def test_upsert_note_uses_temp_utf8_file_and_cleans_it_up(self) -> None:
        captured_body: list[str] = []
        captured_path: list[Path] = []

        def fake_run(cmd, input, capture_output, text, check):  # noqa: A002
            body_path = Path(cmd[5])
            captured_path.append(body_path)
            captured_body.append(body_path.read_text(encoding="utf-8"))
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="updated\n", stderr="")

        html_body = '<h1>Book "Title" \\ 🟡</h1><p>Quoted &amp; safe</p>'
        with patch("apple_books_highlights.notes.subprocess.run", side_effect=fake_run):
            result = upsert_note(
                account="On My Mac",
                folder="Reading",
                title='Book "Title" \\ 🟡',
                html_body=html_body,
                update_existing=True,
            )

        self.assertEqual(result, "updated")
        self.assertEqual(captured_body, [html_body])
        # Temporary file must be cleaned up after osascript returns
        self.assertFalse(captured_path[0].exists())

    def test_run_applescript_error_includes_automation_hint(self) -> None:
        failed = subprocess.CompletedProcess(
            args=["osascript", "-"],
            returncode=1,
            stdout="",
            stderr="execution error: Not authorized to send Apple events to Notes. (-1743)",
        )
        with patch("apple_books_highlights.notes.subprocess.run", return_value=failed):
            with self.assertRaises(AppleScriptError) as ctx:
                run_applescript("tell application \"Notes\" to name of accounts")

        self.assertIn("Automation", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
