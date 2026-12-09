"""Native Qt Sieve script editor with line numbers and inline find/replace."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QPainter,
    QPalette,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .highlighter import SieveHighlighter


class _LineNumberArea(QWidget):
    def __init__(self, editor: SieveCodeEditor) -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:
        self._editor.paint_line_numbers(event)


class SieveCodeEditor(QPlainTextEdit):
    """Lightweight QPlainTextEdit with native line-number gutter and Sieve highlighting."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)

        self._line_number_area = _LineNumberArea(self)
        self.highlighter = SieveHighlighter(self.document())
        self._error_lines: set[int] = set()
        self._warning_lines: set[int] = set()

        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._update_extra_selections)
        self.textChanged.connect(self.clear_error_line)

        self._update_line_number_area_width(0)
        self._update_extra_selections()

    def line_number_area_width(self) -> int:
        digits = len(str(max(1, self.blockCount())))
        return 10 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_line_number_area_width(self, _new_block_count: int) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(0, rect.y(), self._line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width(0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(
            QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height())
        )

    def highlight_error_line(self, line_number: int) -> None:
        """Jump to and highlight a single 1-based error line."""
        self.highlight_diagnostic_lines([line_number], [], jump_to=line_number)

    def highlight_diagnostic_lines(
        self,
        error_lines: list[int],
        warning_lines: list[int] | None = None,
        jump_to: int | None = None,
    ) -> None:
        """Highlight all 1-based error and warning lines and jump to jump_to."""
        self._error_lines = {ln - 1 for ln in error_lines if ln >= 1}
        self._warning_lines = {ln - 1 for ln in (warning_lines or []) if ln >= 1} - self._error_lines
        target = jump_to or (error_lines[0] if error_lines else (warning_lines[0] if warning_lines else None))
        if target is not None and target >= 1:
            block = self.document().findBlockByNumber(target - 1)
            if block.isValid():
                self.setTextCursor(QTextCursor(block))
                self.centerCursor()
        self._update_extra_selections()

    def clear_error_line(self) -> None:
        if self._error_lines or self._warning_lines:
            self._error_lines.clear()
            self._warning_lines.clear()
            self._update_extra_selections()

    def _find_matching_bracket(self) -> tuple[int, int] | None:
        doc = self.document()
        pos = self.textCursor().position()
        pairs = {"{": "}", "(": ")", "}": "{", ")": "("}

        check_pos = None
        ch = ""
        for candidate in (pos, pos - 1):
            if 0 <= candidate < doc.characterCount() - 1:
                c = doc.characterAt(candidate)
                if c in pairs:
                    check_pos = candidate
                    ch = c
                    break
        if check_pos is None:
            return None

        target = pairs[ch]
        step = 1 if ch in ("{", "(") else -1
        depth = 0
        limit = doc.characterCount() - 1
        i = check_pos
        while 0 <= i < limit:
            c = doc.characterAt(i)
            if c == ch:
                depth += 1
            elif c == target:
                depth -= 1
                if depth == 0:
                    return (check_pos, i)
            i += step
        return None

    def _update_extra_selections(self) -> None:
        selections: list[QTextEdit.ExtraSelection] = []
        pal = self.palette()

        if not self.isReadOnly():
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(pal.color(QPalette.ColorRole.AlternateBase))
            sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            sel.cursor = self.textCursor()
            sel.cursor.clearSelection()
            selections.append(sel)

        is_dark = pal.color(QPalette.ColorRole.Base).lightness() < 128
        warn_bg = QColor(130, 100, 20, 85) if is_dark else QColor(255, 240, 180)
        for line_idx in sorted(self._warning_lines):
            block = self.document().findBlockByNumber(line_idx)
            if block.isValid():
                warn_sel = QTextEdit.ExtraSelection()
                warn_sel.format.setBackground(warn_bg)
                warn_sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                warn_sel.cursor = QTextCursor(block)
                warn_sel.cursor.clearSelection()
                selections.append(warn_sel)

        err_bg = QColor(120, 35, 35, 95) if is_dark else QColor(255, 205, 205)
        for line_idx in sorted(self._error_lines):
            block = self.document().findBlockByNumber(line_idx)
            if block.isValid():
                err_sel = QTextEdit.ExtraSelection()
                err_sel.format.setBackground(err_bg)
                err_sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                err_sel.cursor = QTextCursor(block)
                err_sel.cursor.clearSelection()
                selections.append(err_sel)

        match = self._find_matching_bracket()
        if match is not None:
            hl_color = pal.color(QPalette.ColorRole.Highlight)
            hl_color.setAlpha(70)
            for idx in match:
                b_sel = QTextEdit.ExtraSelection()
                b_sel.format.setBackground(hl_color)
                b_sel.format.setFontWeight(QFont.Weight.Bold)
                c = self.textCursor()
                c.setPosition(idx)
                c.setPosition(idx + 1, QTextCursor.MoveMode.KeepAnchor)
                b_sel.cursor = c
                selections.append(b_sel)

        self.setExtraSelections(selections)

    def paint_line_numbers(self, event) -> None:
        painter = QPainter(self._line_number_area)
        pal = self.palette()
        painter.fillRect(event.rect(), pal.color(QPalette.ColorRole.Window))

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        current_block = self.textCursor().blockNumber()

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                color = (
                    pal.color(QPalette.ColorRole.Text)
                    if block_number == current_block
                    else pal.color(QPalette.ColorRole.PlaceholderText)
                )
                painter.setPen(color)
                painter.drawText(
                    0,
                    top,
                    self._line_number_area.width() - 4,
                    self.fontMetrics().height(),
                    Qt.AlignmentFlag.AlignRight,
                    str(block_number + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_number += 1

    def toggle_comment(self) -> None:
        """Toggle '# ' line comments for the current or selected lines."""
        cursor = self.textCursor()
        start = cursor.selectionStart()
        end = cursor.selectionEnd()

        cursor.beginEditBlock()
        cursor.setPosition(start)
        first_block = cursor.blockNumber()
        cursor.setPosition(end)
        if cursor.atBlockStart() and end > start:
            last_block = cursor.blockNumber() - 1
        else:
            last_block = cursor.blockNumber()

        blocks = [self.document().findBlockByNumber(n) for n in range(first_block, last_block + 1)]
        non_empty = [b for b in blocks if b.text().strip()]
        should_uncomment = bool(non_empty) and all(b.text().lstrip().startswith("#") for b in non_empty)

        for block in blocks:
            text = block.text()
            if not text.strip():
                continue
            c = QTextCursor(block)
            if should_uncomment:
                idx = text.find("#")
                if idx != -1:
                    c.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.MoveAnchor, idx)
                    remove_len = 2 if text[idx : idx + 2] == "# " else 1
                    c.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, remove_len)
                    c.removeSelectedText()
            else:
                c.insertText("# ")
        cursor.endEditBlock()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Tab and not event.modifiers():
            self.insertPlainText("    ")
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers():
            line_text = self.textCursor().block().text()
            indent = line_text[: len(line_text) - len(line_text.lstrip(" \t"))]
            if line_text.rstrip().endswith("{"):
                indent += "    "
            super().keyPressEvent(event)
            self.insertPlainText(indent)
            return
        super().keyPressEvent(event)


class FindReplaceBar(QWidget):
    """Compact inline find and replace bar."""

    def __init__(self, editor: SieveCodeEditor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._editor = editor

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.find_input = QLineEdit()
        self.find_input.setPlaceholderText("Find...")
        self.replace_input = QLineEdit()
        self.replace_input.setPlaceholderText("Replace with...")

        self.prev_btn = QPushButton("Previous")
        self.next_btn = QPushButton("Next")
        self.replace_btn = QPushButton("Replace")
        self.replace_all_btn = QPushButton("Replace All")
        self.close_btn = QPushButton("Close")

        layout.addWidget(QLabel("Find:"))
        layout.addWidget(self.find_input, 1)
        layout.addWidget(self.prev_btn)
        layout.addWidget(self.next_btn)
        layout.addWidget(QLabel("Replace:"))
        layout.addWidget(self.replace_input, 1)
        layout.addWidget(self.replace_btn)
        layout.addWidget(self.replace_all_btn)
        layout.addWidget(self.close_btn)

        self.find_input.returnPressed.connect(self.find_next)
        self.next_btn.clicked.connect(self.find_next)
        self.prev_btn.clicked.connect(self.find_previous)
        self.replace_btn.clicked.connect(self.replace_one)
        self.replace_all_btn.clicked.connect(self.replace_all)
        self.close_btn.clicked.connect(self.hide)

        self.hide()

    def open_find(self) -> None:
        selected = self._editor.textCursor().selectedText()
        if selected and "\u2029" not in selected:
            self.find_input.setText(selected)
        self.show()
        self.find_input.setFocus()
        self.find_input.selectAll()

    def find_next(self) -> None:
        query = self.find_input.text()
        if not query:
            return
        if not self._editor.find(query):
            cursor = self._editor.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.Start)
            self._editor.setTextCursor(cursor)
            self._editor.find(query)

    def find_previous(self) -> None:
        query = self.find_input.text()
        if not query:
            return
        flags = QTextDocument.FindFlag.FindBackward
        if not self._editor.find(query, flags):
            cursor = self._editor.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self._editor.setTextCursor(cursor)
            self._editor.find(query, flags)

    def replace_one(self) -> None:
        query = self.find_input.text()
        if not query:
            return
        cursor = self._editor.textCursor()
        if cursor.hasSelection() and cursor.selectedText() == query:
            cursor.insertText(self.replace_input.text())
        self.find_next()

    def replace_all(self) -> None:
        query = self.find_input.text()
        if not query:
            return
        replacement = self.replace_input.text()
        cursor = self._editor.textCursor()
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        self._editor.setTextCursor(cursor)
        while self._editor.find(query):
            self._editor.textCursor().insertText(replacement)
        cursor.endEditBlock()


class EditorContainer(QWidget):
    """Combines SieveCodeEditor and FindReplaceBar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.editor = SieveCodeEditor(self)
        self.find_bar = FindReplaceBar(self.editor, self)

        layout.addWidget(self.editor, 1)
        layout.addWidget(self.find_bar)
