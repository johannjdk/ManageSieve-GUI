"""Syntax highlighter for Sieve (RFC 5228) scripts."""

from __future__ import annotations

from typing import Tuple

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QPalette, QSyntaxHighlighter, QTextCharFormat, QTextDocument
from PySide6.QtWidgets import QApplication


class SieveHighlighter(QSyntaxHighlighter):
    """Lightweight RFC 5228 Sieve syntax highlighter using system-palette-aware colors."""

    _CONTROL_KEYWORDS = (
        "require",
        "if",
        "elsif",
        "else",
        "stop",
        "keep",
        "discard",
        "redirect",
        "fileinto",
        "reject",
        "ereject",
        "vacation",
        "set",
        "setflag",
        "addflag",
        "removeflag",
        "notify",
        "denotify",
        "include",
        "return",
        "global",
        "foreverypart",
        "break",
        "extracttext",
        "replace",
        "enclose",
    )

    _TEST_KEYWORDS = (
        "address",
        "allof",
        "anyof",
        "body",
        "currentdate",
        "date",
        "duplicate",
        "envelope",
        "environment",
        "exists",
        "false",
        "hasflag",
        "header",
        "ihave",
        "mailboxexists",
        "metadata",
        "metadataexists",
        "not",
        "servermetadata",
        "servermetadataexists",
        "size",
        "spamtest",
        "string",
        "true",
        "valid_notify_method",
        "virustest",
    )

    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)
        self._rules: list[Tuple[QRegularExpression, QTextCharFormat]] = []
        self._comment_format = QTextCharFormat()
        self._string_format = QTextCharFormat()
        self._block_comment_start = QRegularExpression(r"/\*")
        self._block_comment_end = QRegularExpression(r"\*/")
        self._setup_rules()

    def _setup_rules(self) -> None:
        app = QApplication.instance()
        palette = app.palette() if isinstance(app, QApplication) else QPalette()
        is_dark = palette.color(QPalette.ColorRole.Base).lightness() < 128

        kw_color = QColor("#569CD6") if is_dark else QColor("#005CC5")
        test_color = QColor("#C586C0") if is_dark else QColor("#6F42C1")
        tag_color = QColor("#9CDCFE") if is_dark else QColor("#032F62")
        str_color = QColor("#CE9178") if is_dark else QColor("#A31515")
        num_color = QColor("#B5CEA8") if is_dark else QColor("#098658")
        cmt_color = palette.color(QPalette.ColorRole.PlaceholderText)

        kw_fmt = QTextCharFormat()
        kw_fmt.setForeground(kw_color)
        kw_fmt.setFontWeight(QFont.Weight.Bold)
        kw_pattern = r"\b(" + "|".join(self._CONTROL_KEYWORDS) + r")\b"
        self._rules.append((QRegularExpression(kw_pattern), kw_fmt))

        test_fmt = QTextCharFormat()
        test_fmt.setForeground(test_color)
        test_pattern = r"\b(" + "|".join(self._TEST_KEYWORDS) + r")\b"
        self._rules.append((QRegularExpression(test_pattern), test_fmt))

        tag_fmt = QTextCharFormat()
        tag_fmt.setForeground(tag_color)
        self._rules.append((QRegularExpression(r":[A-Za-z_][A-Za-z0-9_]*"), tag_fmt))

        num_fmt = QTextCharFormat()
        num_fmt.setForeground(num_color)
        self._rules.append((QRegularExpression(r"\b\d+[KMGkmg]?\b"), num_fmt))

        self._string_format.setForeground(str_color)
        self._rules.append((QRegularExpression(r'"(?:\\.|[^"\\])*"'), self._string_format))

        self._comment_format.setForeground(cmt_color)
        self._comment_format.setFontItalic(True)
        self._rules.append((QRegularExpression(r"#[^\n]*"), self._comment_format))

    def highlightBlock(self, text: str) -> None:
        for pattern, fmt in self._rules:
            it = pattern.globalMatch(text)
            while it.hasNext():
                match = it.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), fmt)

        # Multiline /* ... */ comments
        self.setCurrentBlockState(0)
        start_idx = 0
        if self.previousBlockState() != 1:
            match = self._block_comment_start.match(text)
            start_idx = match.capturedStart() if match.hasMatch() else -1

        while start_idx >= 0:
            end_match = self._block_comment_end.match(text, start_idx + 2)
            if end_match.hasMatch():
                end_idx = end_match.capturedStart()
                length = end_idx - start_idx + end_match.capturedLength()
                self.setFormat(start_idx, length, self._comment_format)
                next_match = self._block_comment_start.match(text, start_idx + length)
                start_idx = next_match.capturedStart() if next_match.hasMatch() else -1
            else:
                self.setCurrentBlockState(1)
                self.setFormat(start_idx, len(text) - start_idx, self._comment_format)
                break
