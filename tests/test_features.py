"""Unit tests for rule builder, editor helpers, and diff dialog."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QTextCursor
from PySide6.QtWidgets import QApplication

from managesieve_gui.profiles import ConnectionProfile
from managesieve_gui.ui.editor import SieveCodeEditor
from managesieve_gui.windows.dialogs import DiffDialog
from managesieve_gui.windows.main_window import MainWindow
from managesieve_gui.windows.rule_builder import RuleBuilderDialog, RuleCondition, build_sieve_rule
from managesieve_gui.windows.session_tab import ServerSessionTab

_APP = QApplication.instance() or QApplication([])


class FeatureTests(unittest.TestCase):
    def test_build_sieve_rule_fileinto(self) -> None:
        reqs, code = build_sieve_rule(
            rule_name="Work Alerts",
            match_all=True,
            conditions=[
                RuleCondition("From", ":contains", "alerts@work.example"),
                RuleCondition("Subject", ":is", "Build Failed"),
            ],
            action="fileinto",
            target="Alerts",
            stop_after=True,
        )
        self.assertEqual(reqs, ["fileinto"])
        self.assertIn("# Rule: Work Alerts", code)
        self.assertIn("if allof (", code)
        self.assertIn('address :contains "from" "alerts@work.example"', code)
        self.assertIn('header :is "Subject" "Build Failed"', code)
        self.assertIn('fileinto "Alerts";', code)
        self.assertIn("stop;", code)

    def test_build_sieve_rule_vacation_and_regex(self) -> None:
        reqs, code = build_sieve_rule(
            rule_name="",
            match_all=False,
            conditions=[RuleCondition("Subject", ":regex", "^Urgent.*")],
            action="vacation",
            target="Away until Monday.",
            vacation_days=5,
            vacation_subject="OOO",
        )
        self.assertEqual(reqs, ["regex", "vacation"])
        self.assertIn('vacation :days 5 :subject "OOO" "Away until Monday.";', code)

    def test_editor_toggle_comment_and_error_line(self) -> None:
        editor = SieveCodeEditor()
        editor.setPlainText("keep;\nstop;\n")
        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        cursor.movePosition(QTextCursor.MoveOperation.Down, QTextCursor.MoveMode.KeepAnchor)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)

        editor.toggle_comment()
        self.assertTrue(editor.toPlainText().startswith("# keep;\n# stop;"))

        editor.toggle_comment()
        self.assertTrue(editor.toPlainText().startswith("keep;\nstop;"))

        editor.highlight_error_line(2)
        self.assertEqual(editor.textCursor().blockNumber(), 1)

        diag_msg = (
            "local: line 11: warning: no newline (CRLF) at end of hash comment\n"
            "local: line 6: error: unknown command 'asd'\n"
            "local: error: validation failed."
        )
        errors, warnings = ServerSessionTab.extract_diagnostic_lines(diag_msg)
        self.assertEqual(errors, [6])
        self.assertEqual(warnings, [11])

        editor.setPlainText("\n" * 12)
        editor.highlight_diagnostic_lines(errors, warnings, jump_to=errors[0])
        self.assertEqual(editor._error_lines, {5})
        self.assertEqual(editor._warning_lines, {10})
        self.assertEqual(editor.textCursor().blockNumber(), 5)

    def test_editor_auto_indent_after_brace(self) -> None:
        editor = SieveCodeEditor()
        editor.setPlainText('if header :is "Subject" "Test" {')
        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        editor.setTextCursor(cursor)

        event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
        editor.keyPressEvent(event)
        self.assertEqual(editor.toPlainText(), 'if header :is "Subject" "Test" {\n    ')

    def test_dialogs_instantiate(self) -> None:
        diff = DiffDialog("main", "keep;\n", "discard;\n")
        self.assertIn("Compare with Server: main", diff.windowTitle())
        rb = RuleBuilderDialog()
        self.assertIn("fileinto", rb.generated_code)

    def test_multi_server_tabs(self) -> None:
        win = MainWindow()
        self.assertEqual(win._tabs.count(), 0)
        p1 = ConnectionProfile(name="Server A", host="a.example.com", username="u1")
        p2 = ConnectionProfile(name="Server B", host="b.example.com", username="u2")
        s1 = ServerSessionTab(p1, win)
        s2 = ServerSessionTab(p2, win)
        win._tabs.addTab(s1, s1.tab_title())
        win._tabs.addTab(s2, s2.tab_title())
        win._stack.setCurrentIndex(1)
        win._tabs.setCurrentIndex(1)
        win._update_ui_state()
        self.assertEqual(win._tabs.count(), 2)
        self.assertIn("Server B", win.windowTitle())
        win._on_close_tab(1)
        self.assertEqual(win._tabs.count(), 1)
        self.assertIn("Server A", win.windowTitle())
        win._on_close_tab(0)
        self.assertEqual(win._tabs.count(), 0)
        self.assertEqual(win._stack.currentIndex(), 0)


if __name__ == "__main__":
    unittest.main()
