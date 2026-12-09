"""Lightweight native Qt visual Sieve rule builder."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


@dataclass
class RuleCondition:
    field: str
    operator: str
    value: str


def _escape_sieve(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def build_sieve_rule(
    rule_name: str,
    match_all: bool,
    conditions: list[RuleCondition],
    action: str,
    target: str = "",
    keep_copy: bool = False,
    stop_after: bool = True,
    vacation_days: int = 7,
    vacation_subject: str = "",
) -> tuple[list[str], str]:
    """Generate (required_extensions, sieve_code) from rule parameters."""
    requires: list[str] = []

    def add_req(ext: str) -> None:
        if ext not in requires:
            requires.append(ext)

    cond_lines: list[str] = []
    for cond in conditions:
        field = cond.field.strip()
        val = _escape_sieve(cond.value.strip())
        if not field or not val:
            continue
        if cond.operator == ":regex":
            add_req("regex")
        if field.lower() in ("from", "to", "cc", "bcc"):
            cond_lines.append(f'address {cond.operator} "{field.lower()}" "{val}"')
        else:
            cond_lines.append(f'header {cond.operator} "{_escape_sieve(field)}" "{val}"')

    action_lines: list[str] = []
    if action == "fileinto":
        add_req("fileinto")
        folder = _escape_sieve(target.strip() or "INBOX")
        action_lines.append(f'fileinto "{folder}";')
    elif action == "redirect":
        addr = _escape_sieve(target.strip())
        action_lines.append(f'redirect "{addr}";')
        if keep_copy:
            action_lines.append("keep;")
    elif action == "discard":
        action_lines.append("discard;")
    elif action == "reject":
        add_req("reject")
        msg = _escape_sieve(target.strip() or "Message rejected.")
        action_lines.append(f'reject "{msg}";')
    elif action == "vacation":
        add_req("vacation")
        subj = _escape_sieve(vacation_subject.strip() or "Out of Office")
        body = _escape_sieve(target.strip() or "I am currently unavailable.")
        action_lines.append(f'vacation :days {vacation_days} :subject "{subj}" "{body}";')

    if stop_after and action != "vacation":
        action_lines.append("stop;")

    out: list[str] = []
    if rule_name.strip():
        out.append(f"# Rule: {rule_name.strip()}")

    if not cond_lines:
        out.extend(action_lines)
    else:
        if len(cond_lines) == 1:
            out.append(f"if {cond_lines[0]} {{")
        else:
            combiner = "allof" if match_all else "anyof"
            joined = ",\n    ".join(cond_lines)
            out.append(f"if {combiner} (\n    {joined}\n) {{")
        for line in action_lines:
            out.append(f"    {line}")
        out.append("}")

    return requires, "\n".join(out) + "\n"


class _ConditionRow(QWidget):
    _FIELDS = ["From", "To", "Subject", "Cc", "List-Id", "X-Spam-Flag", "Custom Header"]
    _OPERATORS = [
        ("contains", ":contains"),
        ("equals", ":is"),
        ("matches wildcard", ":matches"),
        ("matches regex", ":regex"),
    ]

    def __init__(self, on_change, on_remove, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.field_combo = QComboBox()
        self.field_combo.addItems(self._FIELDS)
        self.custom_field = QLineEdit()
        self.custom_field.setPlaceholderText("Header name")
        self.custom_field.setVisible(False)

        self.op_combo = QComboBox()
        for label, op in self._OPERATORS:
            self.op_combo.addItem(label, op)

        self.value_edit = QLineEdit()
        self.value_edit.setPlaceholderText("Value...")
        self.remove_btn = QPushButton("Remove")

        layout.addWidget(self.field_combo)
        layout.addWidget(self.custom_field)
        layout.addWidget(self.op_combo)
        layout.addWidget(self.value_edit, 1)
        layout.addWidget(self.remove_btn)

        self.field_combo.currentTextChanged.connect(self._on_field_changed)
        self.field_combo.currentTextChanged.connect(on_change)
        self.custom_field.textChanged.connect(on_change)
        self.op_combo.currentIndexChanged.connect(on_change)
        self.value_edit.textChanged.connect(on_change)
        self.remove_btn.clicked.connect(lambda: on_remove(self))

    def _on_field_changed(self, text: str) -> None:
        self.custom_field.setVisible(text == "Custom Header")

    def to_condition(self) -> RuleCondition:
        field = self.field_combo.currentText()
        if field == "Custom Header":
            field = self.custom_field.text().strip() or "X-Custom"
        return RuleCondition(
            field=field,
            operator=str(self.op_combo.currentData()),
            value=self.value_edit.text(),
        )


class RuleBuilderDialog(QDialog):
    """Visual Sieve rule generator dialog."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Visual Rule Builder")
        self.resize(660, 560)

        self.generated_requires: list[str] = []
        self.generated_code: str = ""

        root = QVBoxLayout(self)

        # Rule name & match mode
        top_form = QFormLayout()
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("Optional rule description")
        self._match_combo = QComboBox()
        self._match_combo.addItem("Match all conditions (AND)", True)
        self._match_combo.addItem("Match any condition (OR)", False)
        top_form.addRow("Rule Name:", self._name_edit)
        top_form.addRow("Matching:", self._match_combo)
        root.addLayout(top_form)

        # Conditions group
        cond_group = QGroupBox("Conditions")
        cond_outer = QVBoxLayout(cond_group)
        self._cond_layout = QVBoxLayout()
        cond_outer.addLayout(self._cond_layout)
        add_cond_btn = QPushButton("Add Condition")
        add_cond_btn.clicked.connect(self._add_condition)
        cond_outer.addWidget(add_cond_btn)
        root.addWidget(cond_group)

        # Action group
        act_group = QGroupBox("Action")
        act_layout = QVBoxLayout(act_group)

        self._action_combo = QComboBox()
        self._action_combo.addItem("Move to folder (fileinto)", "fileinto")
        self._action_combo.addItem("Forward to address (redirect)", "redirect")
        self._action_combo.addItem("Discard message", "discard")
        self._action_combo.addItem("Reject with message", "reject")
        self._action_combo.addItem("Out-of-Office Vacation", "vacation")
        act_layout.addWidget(self._action_combo)

        self._action_stack = QStackedWidget()

        # 0: fileinto
        p_file = QWidget()
        f_file = QFormLayout(p_file)
        self._folder_edit = QLineEdit("Archive")
        f_file.addRow("Target Folder:", self._folder_edit)
        self._action_stack.addWidget(p_file)

        # 1: redirect
        p_redir = QWidget()
        f_redir = QFormLayout(p_redir)
        self._redirect_edit = QLineEdit()
        self._redirect_edit.setPlaceholderText("forward@example.com")
        self._keep_check = QCheckBox("Keep a copy in Inbox")
        f_redir.addRow("Forward To:", self._redirect_edit)
        f_redir.addRow("", self._keep_check)
        self._action_stack.addWidget(p_redir)

        # 2: discard
        p_disc = QWidget()
        f_disc = QFormLayout(p_disc)
        f_disc.addRow(QLabel("Silently discard matching messages."))
        self._action_stack.addWidget(p_disc)

        # 3: reject
        p_rej = QWidget()
        f_rej = QFormLayout(p_rej)
        self._reject_edit = QLineEdit("Message rejected by filter.")
        f_rej.addRow("Rejection Text:", self._reject_edit)
        self._action_stack.addWidget(p_rej)

        # 4: vacation
        p_vac = QWidget()
        f_vac = QFormLayout(p_vac)
        self._vac_days = QSpinBox()
        self._vac_days.setRange(1, 365)
        self._vac_days.setValue(7)
        self._vac_subj = QLineEdit("Out of Office")
        self._vac_body = QLineEdit("I am currently away and will reply upon my return.")
        f_vac.addRow("Reply Interval (days):", self._vac_days)
        f_vac.addRow("Subject:", self._vac_subj)
        f_vac.addRow("Message:", self._vac_body)
        self._action_stack.addWidget(p_vac)

        act_layout.addWidget(self._action_stack)
        self._stop_check = QCheckBox("Stop processing further rules")
        self._stop_check.setChecked(True)
        act_layout.addWidget(self._stop_check)
        root.addWidget(act_group)

        # Preview
        root.addWidget(QLabel("Generated Sieve Code:"))
        self._preview = QPlainTextEdit()
        self._preview.setReadOnly(True)
        self._preview.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self._preview.setMaximumHeight(140)
        root.addWidget(self._preview)

        buttons = QDialogButtonBox()
        buttons.addButton("Insert Rule", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self._rows: list[_ConditionRow] = []

        # Signals
        self._name_edit.textChanged.connect(self._update_preview)
        self._match_combo.currentIndexChanged.connect(self._update_preview)
        self._action_combo.currentIndexChanged.connect(self._on_action_changed)
        self._folder_edit.textChanged.connect(self._update_preview)
        self._redirect_edit.textChanged.connect(self._update_preview)
        self._keep_check.toggled.connect(self._update_preview)
        self._reject_edit.textChanged.connect(self._update_preview)
        self._vac_days.valueChanged.connect(self._update_preview)
        self._vac_subj.textChanged.connect(self._update_preview)
        self._vac_body.textChanged.connect(self._update_preview)
        self._stop_check.toggled.connect(self._update_preview)

        self._add_condition()
        self._update_preview()

    def _add_condition(self) -> None:
        row = _ConditionRow(self._update_preview, self._remove_condition, self)
        self._rows.append(row)
        self._cond_layout.addWidget(row)
        self._update_preview()

    def _remove_condition(self, row: _ConditionRow) -> None:
        if len(self._rows) <= 1:
            row.value_edit.clear()
            return
        self._rows.remove(row)
        self._cond_layout.removeWidget(row)
        row.deleteLater()
        self._update_preview()

    def _on_action_changed(self, index: int) -> None:
        self._action_stack.setCurrentIndex(index)
        self._stop_check.setEnabled(self._action_combo.currentData() != "vacation")
        self._update_preview()

    def _update_preview(self) -> None:
        action = str(self._action_combo.currentData())
        target = ""
        if action == "fileinto":
            target = self._folder_edit.text()
        elif action == "redirect":
            target = self._redirect_edit.text()
        elif action == "reject":
            target = self._reject_edit.text()
        elif action == "vacation":
            target = self._vac_body.text()

        reqs, code = build_sieve_rule(
            rule_name=self._name_edit.text(),
            match_all=bool(self._match_combo.currentData()),
            conditions=[r.to_condition() for r in self._rows],
            action=action,
            target=target,
            keep_copy=self._keep_check.isChecked(),
            stop_after=self._stop_check.isChecked(),
            vacation_days=self._vac_days.value(),
            vacation_subject=self._vac_subj.text(),
        )
        self.generated_requires = reqs
        self.generated_code = code
        self._preview.setPlainText(code)

    def _on_accept(self) -> None:
        self._update_preview()
        self.accept()
