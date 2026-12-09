"""RFC 5804 ManageSieve protocol client."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from enum import Enum
import socket
import ssl
from typing import Optional


class TlsMode(str, Enum):
    """Connection security mode."""

    STARTTLS = "starttls"
    TLS = "tls"
    PLAIN = "plain"


class AuthMethod(str, Enum):
    """SASL authentication mechanism."""

    AUTO = "auto"
    PLAIN = "plain"
    LOGIN = "login"
    EXTERNAL = "external"
    OAUTHBEARER = "oauthbearer"
    XOAUTH2 = "xoauth2"


class ManageSieveError(Exception):
    """Raised when the ManageSieve server returns NO/BYE or a protocol error occurs."""

    def __init__(self, message: str, code: Optional[str] = None, status: str = "NO") -> None:
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class ScriptInfo:
    """Metadata for a Sieve script stored on the server."""

    name: str
    active: bool = False


@dataclass
class ServerCapabilities:
    """Capabilities advertised by the ManageSieve server."""

    implementation: str = ""
    sieve: list[str] = field(default_factory=list)
    sasl: list[str] = field(default_factory=list)
    notify: list[str] = field(default_factory=list)
    starttls: bool = False
    version: str = ""
    maxredirects: Optional[int] = None
    unauthenticated: bool = False
    raw: dict[str, str] = field(default_factory=dict)


class _LineReader:
    """Buffered reader for CRLF-delimited ManageSieve lines and literal blocks."""

    def __init__(self, sock: socket.socket) -> None:
        self._sock = sock
        self._buf = bytearray()

    def replace_socket(self, sock: socket.socket) -> None:
        self._sock = sock
        self._buf.clear()

    def _fill(self) -> None:
        chunk = self._sock.recv(8192)
        if not chunk:
            raise ManageSieveError("Connection closed by server.", status="BYE")
        self._buf.extend(chunk)

    def read_line(self) -> bytes:
        while True:
            idx = self._buf.find(b"\n")
            if idx != -1:
                line = bytes(self._buf[: idx + 1])
                del self._buf[: idx + 1]
                return line.rstrip(b"\r\n")
            self._fill()

    def read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            self._fill()
        data = bytes(self._buf[:n])
        del self._buf[:n]
        return data


def _quote_string(value: str) -> bytes:
    """Encode a string as an RFC 5804 quoted string or literal if multiline/non-ASCII."""
    raw = value.encode("utf-8")
    if b"\r" in raw or b"\n" in raw or any(b < 0x20 or b >= 0x7F for b in raw):
        return f"{{{len(raw)}+}}\r\n".encode("ascii") + raw
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'.encode("utf-8")


def _literal_bytes(value: str) -> bytes:
    """Encode a string as an RFC 5804 non-synchronizing literal."""
    raw = value.encode("utf-8")
    return f"{{{len(raw)}+}}\r\n".encode("ascii") + raw


def _parse_tokens(line: bytes, reader: _LineReader) -> list[str]:
    """Parse a ManageSieve line into tokens, reading literals from reader if needed."""
    tokens: list[str] = []
    i = 0
    n = len(line)

    while i < n:
        ch = line[i : i + 1]
        if ch in (b" ", b"\t"):
            i += 1
            continue

        if ch == b'"':
            i += 1
            buf = bytearray()
            while i < n:
                c = line[i : i + 1]
                if c == b"\\" and i + 1 < n:
                    buf.append(line[i + 1])
                    i += 2
                elif c == b'"':
                    i += 1
                    break
                else:
                    buf.append(line[i])
                    i += 1
            tokens.append(buf.decode("utf-8", errors="replace"))
            continue

        if ch == b"{":
            end = line.find(b"}", i)
            if end != -1:
                size_spec = line[i + 1 : end].decode("ascii", errors="ignore").rstrip("+")
                if size_spec.isdigit():
                    size = int(size_spec)
                    literal = reader.read_exact(size)
                    tokens.append(literal.decode("utf-8", errors="replace"))
                    # Consume remainder of line after literal (usually empty or CRLF already stripped)
                    rest = reader.read_line()
                    if rest:
                        tokens.extend(_parse_tokens(rest, reader))
                    return tokens

        if ch == b"(":
            # Parse response code block like (QUOTA) or (TRYLATER) as a single token
            depth = 1
            start = i
            i += 1
            while i < n and depth > 0:
                if line[i : i + 1] == b"(":
                    depth += 1
                elif line[i : i + 1] == b")":
                    depth -= 1
                i += 1
            tokens.append(line[start:i].decode("utf-8", errors="replace"))
            continue

        start = i
        while i < n and line[i : i + 1] not in (b" ", b"\t"):
            i += 1
        tokens.append(line[start:i].decode("utf-8", errors="replace"))

    return tokens


class ManageSieveClient:
    """Synchronous RFC 5804 ManageSieve client."""

    def __init__(self, timeout: float = 15.0) -> None:
        self._timeout = timeout
        self._sock: Optional[socket.socket] = None
        self._reader: Optional[_LineReader] = None
        self.capabilities = ServerCapabilities()
        self.connected = False
        self.authenticated = False

    def connect(
        self,
        host: str,
        port: int = 4190,
        tls_mode: TlsMode = TlsMode.STARTTLS,
        verify_tls: bool = True,
        client_cert: Optional[str] = None,
        client_key: Optional[str] = None,
    ) -> ServerCapabilities:
        """Connect to a ManageSieve server and negotiate TLS if configured."""
        self.close()

        raw_sock = socket.create_connection((host, port), timeout=self._timeout)
        if tls_mode == TlsMode.TLS:
            ctx = self._build_ssl_context(verify_tls, client_cert, client_key)
            raw_sock = ctx.wrap_socket(raw_sock, server_hostname=host)

        self._sock = raw_sock
        self._reader = _LineReader(raw_sock)
        self.connected = True
        self.authenticated = False

        self.capabilities = self._read_capabilities()

        if tls_mode == TlsMode.STARTTLS:
            if not self.capabilities.starttls:
                self.close()
                raise ManageSieveError("Server does not advertise STARTTLS capability.")
            self._send_command(b"STARTTLS\r\n")
            self._expect_ok()
            ctx = self._build_ssl_context(verify_tls, client_cert, client_key)
            tls_sock = ctx.wrap_socket(self._sock, server_hostname=host)
            self._sock = tls_sock
            self._reader.replace_socket(tls_sock)
            self.capabilities = self._read_capabilities()

        return self.capabilities

    @staticmethod
    def _build_ssl_context(
        verify_tls: bool,
        client_cert: Optional[str] = None,
        client_key: Optional[str] = None,
    ) -> ssl.SSLContext:
        ctx = ssl.create_default_context()
        if client_cert:
            ctx.load_cert_chain(certfile=client_cert, keyfile=client_key or None)
        if not verify_tls:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        return ctx

    def _resolve_auth_method(self, requested: AuthMethod) -> AuthMethod:
        if requested != AuthMethod.AUTO:
            return requested
        mechs = [m.upper() for m in self.capabilities.sasl]
        for candidate in (
            AuthMethod.PLAIN,
            AuthMethod.LOGIN,
            AuthMethod.EXTERNAL,
            AuthMethod.OAUTHBEARER,
            AuthMethod.XOAUTH2,
        ):
            if candidate.value.upper() in mechs:
                return candidate
        if not mechs:
            return AuthMethod.PLAIN
        raise ManageSieveError(
            f"No supported SASL mechanism (server offers: {', '.join(mechs)})."
        )

    def authenticate(
        self,
        username: str,
        password: str,
        method: AuthMethod = AuthMethod.AUTO,
    ) -> None:
        """Authenticate using the selected or auto-negotiated SASL mechanism."""
        self._require_connected()
        chosen = self._resolve_auth_method(method)

        if chosen == AuthMethod.PLAIN:
            payload = f"\x00{username}\x00{password}".encode("utf-8")
            encoded = base64.b64encode(payload).decode("ascii")
            self._send_command(b'AUTHENTICATE "PLAIN" ' + _quote_string(encoded) + b"\r\n")
            self._expect_ok()
        elif chosen == AuthMethod.LOGIN:
            self._send_command(b'AUTHENTICATE "LOGIN"\r\n')
            self._expect_continuation()
            user_b64 = base64.b64encode(username.encode("utf-8")).decode("ascii")
            self._send_command(_quote_string(user_b64) + b"\r\n")
            self._expect_continuation()
            pass_b64 = base64.b64encode(password.encode("utf-8")).decode("ascii")
            self._send_command(_quote_string(pass_b64) + b"\r\n")
            self._expect_ok()
        elif chosen == AuthMethod.EXTERNAL:
            encoded = base64.b64encode(username.encode("utf-8")).decode("ascii")
            self._send_command(b'AUTHENTICATE "EXTERNAL" ' + _quote_string(encoded) + b"\r\n")
            self._expect_ok()
        elif chosen == AuthMethod.OAUTHBEARER:
            payload = f"n,a={username},\x01auth=Bearer {password}\x01\x01".encode("utf-8")
            encoded = base64.b64encode(payload).decode("ascii")
            self._send_command(b'AUTHENTICATE "OAUTHBEARER" ' + _quote_string(encoded) + b"\r\n")
            self._expect_ok()
        elif chosen == AuthMethod.XOAUTH2:
            payload = f"user={username}\x01auth=Bearer {password}\x01\x01".encode("utf-8")
            encoded = base64.b64encode(payload).decode("ascii")
            self._send_command(b'AUTHENTICATE "XOAUTH2" ' + _quote_string(encoded) + b"\r\n")
            self._expect_ok()

        self.authenticated = True
        # Refresh capabilities after auth (RFC 5804 servers may update capabilities)
        self.capability()

    def capability(self) -> ServerCapabilities:
        """Query server capabilities via CAPABILITY command."""
        self._require_connected()
        self._send_command(b"CAPABILITY\r\n")
        self.capabilities = self._read_capabilities()
        return self.capabilities

    def list_scripts(self) -> list[ScriptInfo]:
        """Return all scripts on the server."""
        self._require_connected()
        self._send_command(b"LISTSCRIPTS\r\n")
        lines = self._read_until_ok()
        scripts: list[ScriptInfo] = []
        for tokens in lines:
            if not tokens:
                continue
            name = tokens[0]
            active = len(tokens) > 1 and tokens[1].upper() == "ACTIVE"
            scripts.append(ScriptInfo(name=name, active=active))
        return scripts

    def get_script(self, name: str) -> str:
        """Fetch the contents of a script."""
        self._require_connected()
        self._send_command(b"GETSCRIPT " + _quote_string(name) + b"\r\n")
        lines = self._read_until_ok()
        if not lines or not lines[0]:
            return ""
        return lines[0][0]

    def put_script(self, name: str, content: str) -> Optional[str]:
        """Upload or overwrite a script. Returns warning message if any."""
        self._require_connected()
        cmd = b"PUTSCRIPT " + _quote_string(name) + b" " + _literal_bytes(content) + b"\r\n"
        self._send_command(cmd)
        return self._expect_ok()

    def check_script(self, content: str) -> Optional[str]:
        """Validate script syntax on the server without saving. Returns warning if any."""
        self._require_connected()
        cmd = b"CHECKSCRIPT " + _literal_bytes(content) + b"\r\n"
        self._send_command(cmd)
        return self._expect_ok()

    def set_active(self, name: str) -> None:
        """Set the active script, or pass '' to deactivate all scripts."""
        self._require_connected()
        self._send_command(b"SETACTIVE " + _quote_string(name) + b"\r\n")
        self._expect_ok()

    def delete_script(self, name: str) -> None:
        """Delete a script from the server."""
        self._require_connected()
        self._send_command(b"DELETESCRIPT " + _quote_string(name) + b"\r\n")
        self._expect_ok()

    def rename_script(self, old_name: str, new_name: str) -> None:
        """Rename a script on the server."""
        self._require_connected()
        cmd = b"RENAMESCRIPT " + _quote_string(old_name) + b" " + _quote_string(new_name) + b"\r\n"
        self._send_command(cmd)
        self._expect_ok()

    def have_space(self, name: str, size_bytes: int) -> bool:
        """Check whether the server has quota space for a script of size_bytes."""
        self._require_connected()
        cmd = b"HAVESPACE " + _quote_string(name) + f" {size_bytes}\r\n".encode("ascii")
        self._send_command(cmd)
        try:
            self._expect_ok()
            return True
        except ManageSieveError:
            return False

    def noop(self, tag: Optional[str] = None) -> None:
        """Send a NOOP keep-alive."""
        self._require_connected()
        if tag:
            self._send_command(b"NOOP " + _quote_string(tag) + b"\r\n")
        else:
            self._send_command(b"NOOP\r\n")
        self._expect_ok()

    def logout(self) -> None:
        """Log out cleanly and close the connection."""
        if self.connected and self._sock is not None:
            try:
                self._send_command(b"LOGOUT\r\n")
                self._expect_ok()
            except (OSError, ManageSieveError):
                pass
        self.close()

    def close(self) -> None:
        """Close the underlying socket."""
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None
        self._reader = None
        self.connected = False
        self.authenticated = False

    def _require_connected(self) -> None:
        if not self.connected or self._sock is None or self._reader is None:
            raise ManageSieveError("Not connected to a ManageSieve server.")

    def _send_command(self, data: bytes) -> None:
        assert self._sock is not None
        try:
            self._sock.sendall(data)
        except OSError as exc:
            self.close()
            raise ManageSieveError(f"Network error: {exc}") from exc

    def _read_capabilities(self) -> ServerCapabilities:
        lines = self._read_until_ok()
        caps = ServerCapabilities()
        for tokens in lines:
            if not tokens:
                continue
            key = tokens[0].upper()
            val = tokens[1] if len(tokens) > 1 else ""
            caps.raw[key] = val
            if key == "IMPLEMENTATION":
                caps.implementation = val
            elif key == "SIEVE":
                caps.sieve = val.split()
            elif key == "SASL":
                caps.sasl = val.split()
            elif key == "NOTIFY":
                caps.notify = val.split()
            elif key == "STARTTLS":
                caps.starttls = True
            elif key == "VERSION":
                caps.version = val
            elif key == "MAXREDIRECTS" and val.isdigit():
                caps.maxredirects = int(val)
            elif key == "UNAUTHENTICATE":
                caps.unauthenticated = True
        return caps

    def _read_until_ok(self) -> list[list[str]]:
        assert self._reader is not None
        data_lines: list[list[str]] = []
        while True:
            raw = self._reader.read_line()
            if not raw:
                continue
            tokens = _parse_tokens(raw, self._reader)
            if not tokens:
                continue
            head = tokens[0].upper()
            if head == "OK":
                return data_lines
            if head in ("NO", "BYE"):
                self._raise_response_error(head, tokens[1:])
            data_lines.append(tokens)

    def _expect_ok(self) -> Optional[str]:
        assert self._reader is not None
        while True:
            raw = self._reader.read_line()
            if not raw:
                continue
            tokens = _parse_tokens(raw, self._reader)
            if not tokens:
                continue
            head = tokens[0].upper()
            if head == "OK":
                return self._extract_message(tokens[1:])
            if head in ("NO", "BYE"):
                self._raise_response_error(head, tokens[1:])

    def _expect_continuation(self) -> None:
        assert self._reader is not None
        while True:
            raw = self._reader.read_line()
            if not raw:
                continue
            tokens = _parse_tokens(raw, self._reader)
            if not tokens:
                continue
            head = tokens[0].upper()
            if head in ("NO", "BYE"):
                self._raise_response_error(head, tokens[1:])
            # Server sends base64 challenge as a single quoted/literal string
            return

    @staticmethod
    def _extract_message(rest: list[str]) -> Optional[str]:
        if not rest:
            return None
        parts: list[str] = []
        for tok in rest:
            if tok.startswith("(") and tok.endswith(")"):
                parts.append(tok)
            else:
                parts.append(tok)
        msg = " ".join(parts).strip()
        return msg or None

    def _raise_response_error(self, status: str, rest: list[str]) -> None:
        if status == "BYE":
            self.close()
        code: Optional[str] = None
        msg_parts: list[str] = []
        for tok in rest:
            if code is None and tok.startswith("(") and tok.endswith(")"):
                code = tok[1:-1]
            else:
                msg_parts.append(tok)
        message = " ".join(msg_parts).strip() or f"Server returned {status}"
        raise ManageSieveError(message, code=code, status=status)
