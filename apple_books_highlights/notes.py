from __future__ import annotations

import logging
import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

log = logging.getLogger("apple_books_highlights.notes")


class AppleScriptError(Exception):
    """Raised when an osascript command fails."""


_LIST_ACCOUNTS_SCRIPT = """
tell application "Notes"
    set acctNames to name of accounts
    set AppleScript's text item delimiters to linefeed
    return acctNames as text
end tell
"""

_LIST_FOLDERS_SCRIPT = """
on run argv
    set targetAccount to item 1 of argv
    tell application "Notes"
        tell account targetAccount
            set folderNames to name of folders
        end tell
    end tell
    set AppleScript's text item delimiters to linefeed
    return folderNames as text
end run
"""

_UPSERT_NOTE_SCRIPT = """
on run argv
    set targetAccount to item 1 of argv
    set targetFolder to item 2 of argv
    set targetTitle to item 3 of argv
    set bodyFilePath to item 4 of argv
    set shouldUpdate to (item 5 of argv) is "true"

    set noteBody to read (POSIX file bodyFilePath) as «class utf8»

    tell application "Notes"
        tell account targetAccount
            tell folder targetFolder
                if shouldUpdate then
                    set matchingNotes to (notes whose name is targetTitle)
                    if (count of matchingNotes) > 0 then
                        set body of item 1 of matchingNotes to noteBody
                        return "updated"
                    end if
                end if
                make new note with properties {body:noteBody}
                return "created"
            end tell
        end tell
    end tell
end run
"""


def run_applescript(script: str, args: Sequence[str] = ()) -> str:
    """Execute an AppleScript via stdin and argv, raising AppleScriptError on failure."""
    cmd = ["osascript", "-", *args]
    try:
        result = subprocess.run(
            cmd,
            input=script,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise AppleScriptError(
            "osascript not found. Exporting to Apple Notes requires macOS."
        ) from exc

    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        hint = ""
        if "-1743" in stderr:
            hint = (
                "\nGrant Automation permission for Apple Notes in:\n"
                "  System Settings -> Privacy & Security -> Automation"
            )
        elif "-1728" in stderr:
            hint = (
                "\nCheck that the configured Apple Notes account and folder exist "
                "(try running with --reconfigure)."
            )
        raise AppleScriptError(
            f"AppleScript failed (exit code {result.returncode}): {stderr}{hint}"
        )

    return result.stdout.strip()


def _parse_lines(raw_output: str) -> list[str]:
    return [line.strip() for line in raw_output.splitlines() if line.strip()]


def list_accounts() -> list[str]:
    """Return available Apple Notes account names."""
    raw = run_applescript(_LIST_ACCOUNTS_SCRIPT)
    return _parse_lines(raw)


def list_folders(account: str) -> list[str]:
    """Return folder names inside the specified Apple Notes account."""
    raw = run_applescript(_LIST_FOLDERS_SCRIPT, [account])
    return _parse_lines(raw)


def upsert_note(
    account: str,
    folder: str,
    title: str,
    html_body: str,
    *,
    update_existing: bool = True,
) -> Literal["created", "updated"]:
    """Create or update an Apple Note with UTF-8 HTML content.

    Passes HTML via a temporary UTF-8 file so quotes, backslashes, Unicode,
    and large note bodies never break AppleScript or exceed CLI argument limits.
    """
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".html",
            prefix="apple_books_note_",
            delete=False,
        ) as handle:
            handle.write(html_body)
            tmp_path = Path(handle.name)

        log.debug(
            "Upserting note '%s' in %s/%s (update_existing=%s)",
            title,
            account,
            folder,
            update_existing,
        )
        status = run_applescript(
            _UPSERT_NOTE_SCRIPT,
            [
                account,
                folder,
                title,
                str(tmp_path),
                "true" if update_existing else "false",
            ],
        )
        return "updated" if status == "updated" else "created"
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
