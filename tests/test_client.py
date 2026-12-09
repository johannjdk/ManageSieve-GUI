"""Unit tests for the RFC 5804 ManageSieve client using a mock TCP server."""

from __future__ import annotations

import base64
import socket
import threading
import unittest

from managesieve_gui.client import ManageSieveClient, ManageSieveError, TlsMode


class _MockManageSieveServer:
    def __init__(self) -> None:
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(1)
        self.port = self._srv.getsockname()[1]
        self.scripts: dict[str, str] = {
            "main": 'require ["fileinto"];\nfileinto "INBOX";\n',
            "backup": "keep;\n",
        }
        self.active: str | None = "main"
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def close(self) -> None:
        try:
            self._srv.close()
        except OSError:
            pass

    def _send_caps(self, conn: socket.socket) -> None:
        caps = (
            '"IMPLEMENTATION" "MockSieve 1.0"\r\n'
            '"SIEVE" "fileinto reject vacation"\r\n'
            '"SASL" "PLAIN"\r\n'
            '"MAXREDIRECTS" "5"\r\n'
            '"VERSION" "1.0"\r\n'
            "OK\r\n"
        )
        conn.sendall(caps.encode("utf-8"))

    def _serve(self) -> None:
        try:
            conn, _ = self._srv.accept()
        except OSError:
            return
        with conn:
            self._send_caps(conn)
            buf = bytearray()

            def read_line() -> bytes:
                while b"\n" not in buf:
                    chunk = conn.recv(4096)
                    if not chunk:
                        return b""
                    buf.extend(chunk)
                idx = buf.find(b"\n")
                line = bytes(buf[: idx + 1])
                del buf[: idx + 1]
                return line.rstrip(b"\r\n")

            def read_exact(n: int) -> bytes:
                while len(buf) < n:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    buf.extend(chunk)
                data = bytes(buf[:n])
                del buf[:n]
                return data

            while True:
                line = read_line()
                if not line:
                    break
                text = line.decode("utf-8")
                upper = text.upper()

                if upper.startswith("AUTHENTICATE"):
                    # Expect "PLAIN" "<b64>"
                    parts = text.split(" ", 2)
                    b64 = parts[2].strip('"')
                    raw = base64.b64decode(b64).decode("utf-8")
                    if raw == "\x00alice\x00secret":
                        conn.sendall(b"OK\r\n")
                    else:
                        conn.sendall(b'NO "Authentication failed"\r\n')

                elif upper == "CAPABILITY":
                    self._send_caps(conn)

                elif upper == "LISTSCRIPTS":
                    for name in self.scripts:
                        if name == self.active:
                            conn.sendall(f'"{name}" ACTIVE\r\n'.encode("utf-8"))
                        else:
                            conn.sendall(f'"{name}"\r\n'.encode("utf-8"))
                    conn.sendall(b"OK\r\n")

                elif upper.startswith("GETSCRIPT "):
                    name = text.split(" ", 1)[1].strip('"')
                    if name in self.scripts:
                        data = self.scripts[name].encode("utf-8")
                        conn.sendall(f"{{{len(data)}}}\r\n".encode("ascii") + data + b"\r\nOK\r\n")
                    else:
                        conn.sendall(b'NO (NONEXISTENT) "Script does not exist"\r\n')

                elif upper.startswith("PUTSCRIPT "):
                    rest = text[len("PUTSCRIPT ") :]
                    name_part, lit_part = rest.split(" ", 1)
                    name = name_part.strip('"')
                    size = int(lit_part.strip("{}+"))
                    content = read_exact(size).decode("utf-8")
                    read_line()  # trailing CRLF
                    self.scripts[name] = content
                    conn.sendall(b'OK (WARNINGS) "Saved with notice"\r\n')

                elif upper.startswith("CHECKSCRIPT "):
                    lit_part = text[len("CHECKSCRIPT ") :]
                    size = int(lit_part.strip("{}+"))
                    content = read_exact(size).decode("utf-8")
                    read_line()
                    if "SYNTAX_ERROR" in content:
                        conn.sendall(b'NO "line 1: syntax error"\r\n')
                    else:
                        conn.sendall(b"OK\r\n")

                elif upper.startswith("SETACTIVE "):
                    name = text.split(" ", 1)[1].strip('"')
                    self.active = name or None
                    conn.sendall(b"OK\r\n")

                elif upper.startswith("RENAMESCRIPT "):
                    parts = text.split(" ")
                    old_n = parts[1].strip('"')
                    new_n = parts[2].strip('"')
                    self.scripts[new_n] = self.scripts.pop(old_n)
                    if self.active == old_n:
                        self.active = new_n
                    conn.sendall(b"OK\r\n")

                elif upper.startswith("DELETESCRIPT "):
                    name = text.split(" ", 1)[1].strip('"')
                    self.scripts.pop(name, None)
                    conn.sendall(b"OK\r\n")

                elif upper.startswith("HAVESPACE "):
                    conn.sendall(b"OK\r\n")

                elif upper.startswith("NOOP"):
                    conn.sendall(b"OK\r\n")

                elif upper == "LOGOUT":
                    conn.sendall(b"OK\r\n")
                    break


class ManageSieveClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = _MockManageSieveServer()
        self.client = ManageSieveClient(timeout=5.0)

    def tearDown(self) -> None:
        self.client.close()
        self.server.close()

    def test_full_workflow(self) -> None:
        caps = self.client.connect("127.0.0.1", self.server.port, tls_mode=TlsMode.PLAIN)
        self.assertEqual(caps.implementation, "MockSieve 1.0")
        self.assertIn("fileinto", caps.sieve)
        self.assertEqual(caps.maxredirects, 5)

        self.client.authenticate("alice", "secret")
        self.assertTrue(self.client.authenticated)

        scripts = self.client.list_scripts()
        self.assertEqual(len(scripts), 2)
        self.assertTrue(any(s.name == "main" and s.active for s in scripts))

        content = self.client.get_script("main")
        self.assertIn('fileinto "INBOX";', content)

        warning = self.client.put_script("new_script", "keep;\n")
        self.assertIn("WARNINGS", warning or "")

        self.assertIsNone(self.client.check_script("keep;\n"))
        with self.assertRaises(ManageSieveError):
            self.client.check_script("SYNTAX_ERROR")

        self.client.set_active("new_script")
        self.client.rename_script("new_script", "renamed_script")
        scripts = self.client.list_scripts()
        self.assertTrue(any(s.name == "renamed_script" and s.active for s in scripts))

        self.assertTrue(self.client.have_space("test", 128))
        self.client.noop("ping")
        self.client.delete_script("backup")
        self.client.logout()
        self.assertFalse(self.client.connected)


if __name__ == "__main__":
    unittest.main()
