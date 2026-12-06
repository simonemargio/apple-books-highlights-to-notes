from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum


class HighlightStyle(IntEnum):
    """Apple Books ZANNOTATIONSTYLE values."""

    UNDERLINE = 0
    GREEN = 1
    BLUE = 2
    YELLOW = 3
    PINK = 4
    PURPLE = 5

    @classmethod
    def from_raw(cls, value: int | None) -> HighlightStyle | None:
        if value is None:
            return None
        try:
            return cls(int(value))
        except (ValueError, TypeError):
            return None

    @property
    def label(self) -> str:
        return {
            HighlightStyle.UNDERLINE: "Underline",
            HighlightStyle.GREEN: "Green",
            HighlightStyle.BLUE: "Blue",
            HighlightStyle.YELLOW: "Yellow",
            HighlightStyle.PINK: "Pink",
            HighlightStyle.PURPLE: "Purple",
        }[self]

    @property
    def indicator(self) -> str:
        return {
            HighlightStyle.UNDERLINE: "〰️",
            HighlightStyle.GREEN: "🟢",
            HighlightStyle.BLUE: "🔵",
            HighlightStyle.YELLOW: "🟡",
            HighlightStyle.PINK: "🩷",
            HighlightStyle.PURPLE: "🟣",
        }[self]


@dataclass(frozen=True)
class Highlight:
    selected_text: str
    note: str | None = None
    representative_text: str | None = None
    chapter: str | None = None
    style: HighlightStyle | None = None
    location: str | None = None
    location_range_start: int | None = None
    created_at: datetime | None = None
    modified_at: datetime | None = None

    @property
    def clean_note(self) -> str | None:
        if not self.note:
            return None
        stripped = self.note.strip()
        return stripped or None

    @property
    def clean_chapter(self) -> str | None:
        if not self.chapter:
            return None
        stripped = self.chapter.strip()
        return stripped or None


@dataclass
class Book:
    asset_id: str
    title: str
    author: str | None = None
    highlights: list[Highlight] = field(default_factory=list)

    @property
    def display_author(self) -> str:
        if self.author and self.author.strip():
            return self.author.strip()
        return "Unknown Author"


@dataclass(frozen=True)
class AppConfig:
    account: str
    folder: str


@dataclass
class ExportSummary:
    books_processed: int = 0
    highlights_exported: int = 0
    notes_created: int = 0
    notes_updated: int = 0
    markdown_files_written: int = 0
