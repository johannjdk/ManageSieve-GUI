"""Built-in Sieve script templates."""

from __future__ import annotations

TEMPLATES: dict[str, str] = {
    "Empty Script": (
        'require ["fileinto"];\n\n'
        "# Write your Sieve filter rules below.\n"
    ),
    "Move by Sender": (
        'require ["fileinto"];\n\n'
        'if address :is "from" "notifications@example.com" {\n'
        '    fileinto "Notifications";\n'
        "    stop;\n"
        "}\n"
    ),
    "Move by Subject": (
        'require ["fileinto"];\n\n'
        'if header :contains "subject" "[Project]" {\n'
        '    fileinto "Projects";\n'
        "    stop;\n"
        "}\n"
    ),
    "Out-of-Office Vacation": (
        'require ["vacation"];\n\n'
        "vacation\n"
        "    :days 7\n"
        '    :subject "Out of Office"\n'
        '    "I am currently away and will respond when I return.";\n'
    ),
    "Forward and Keep Copy": (
        'if header :contains "subject" "Urgent" {\n'
        '    redirect "backup@example.com";\n'
        "    keep;\n"
        "}\n"
    ),
    "Spam Filter": (
        'require ["fileinto"];\n\n'
        'if header :is "X-Spam-Flag" "YES" {\n'
        '    fileinto "Junk";\n'
        "    stop;\n"
        "}\n"
    ),
    "Mailing List": (
        'require ["fileinto", "subaddress"];\n\n'
        'if header :contains "List-Id" "<list.example.org>" {\n'
        '    fileinto "Lists/Example";\n'
        "    stop;\n"
        "}\n"
    ),
}
