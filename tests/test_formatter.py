from __future__ import annotations

import unittest
from datetime import datetime, timezone

from apple_books_highlights.formatter import (
    FormatOptions,
    format_book_html,
    format_book_markdown,
    format_combined_html,
    format_combined_markdown,
    sanitize_filename,
)
from apple_books_highlights.models import Book, Highlight, HighlightStyle


class FormatterTests(unittest.TestCase):
    def _sample_book(self) -> Book:
        return Book(
            asset_id="b1",
            title='Clean Code & "Design" <101>',
            author=None,
            highlights=[
                Highlight(
                    selected_text='Line 1 <tag>\nLine 2 "quoted" & more',
                    note="My <personal> note\nsecond line",
                    chapter="Chapter 1: Intro",
                    style=HighlightStyle.YELLOW,
                    created_at=datetime(2025, 3, 15, 10, 30, tzinfo=timezone.utc),
                ),
                Highlight(
                    selected_text="Second quote in same chapter",
                    chapter="Chapter 1: Intro",
                    style=HighlightStyle.GREEN,
                ),
            ],
        )

    def test_format_book_html_escapes_and_uses_h1_title(self) -> None:
        book = self._sample_book()
        html_out = format_book_html(
            book,
            FormatOptions(include_colors=True, include_dates=True, include_chapters=True),
        )

        self.assertTrue(html_out.startswith("<h1>Clean Code &amp; &quot;Design&quot; &lt;101&gt;</h1>"))
        self.assertIn("Unknown Author", html_out)
        self.assertNotIn("None", html_out)
        # Chapter heading appears only once for two consecutive highlights in same chapter
        self.assertEqual(html_out.count("<h3>Chapter 1: Intro</h3>"), 1)
        self.assertIn("Line 1 &lt;tag&gt;<br>Line 2 &quot;quoted&quot; &amp; more", html_out)
        self.assertIn("<b>Note:</b> My &lt;personal&gt; note<br>second line", html_out)
        self.assertIn("🟡", html_out)
        self.assertIn("2025-03-15", html_out)

    def test_format_book_markdown_includes_frontmatter_and_blocks(self) -> None:
        book = self._sample_book()
        md_out = format_book_markdown(
            book,
            FormatOptions(include_colors=True, include_dates=True, include_chapters=True),
            exported_on=datetime(2026, 12, 4),
        )

        self.assertIn('title: "Clean Code & \\"Design\\" <101>"', md_out)
        self.assertIn('author: "Unknown Author"', md_out)
        self.assertIn("highlights: 2", md_out)
        self.assertIn("exported: 2026-12-04", md_out)
        self.assertIn("## Chapter 1: Intro", md_out)
        self.assertIn('> Line 1 <tag>\n> Line 2 "quoted" & more', md_out)
        self.assertIn("🟡 Yellow · 2025-03-15", md_out)
        self.assertIn("**Note:** My <personal> note\nsecond line", md_out)

    def test_format_combined_html_and_markdown(self) -> None:
        book = self._sample_book()
        html_out = format_combined_html([book], "Apple-Books-2026-12-04")
        self.assertTrue(html_out.startswith("<h1>Apple-Books-2026-12-04</h1>"))
        self.assertIn("1 books &middot; 2 highlights", html_out)

        md_out = format_combined_markdown(
            [book],
            "Apple Books Export",
            exported_on=datetime(2026, 12, 4),
        )
        self.assertIn("# Apple Books Export", md_out)
        self.assertIn("### Chapter 1: Intro", md_out)

    def test_sanitize_filename(self) -> None:
        self.assertEqual(sanitize_filename('Book: A/B? "Test" *'), "Book- A-B- -Test")
        self.assertEqual(sanitize_filename("   ...  "), "untitled")
        self.assertLessEqual(len(sanitize_filename("a" * 200, max_length=50)), 50)


if __name__ == "__main__":
    unittest.main()
