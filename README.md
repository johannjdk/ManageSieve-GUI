# ManageSieve GUI

A lightweight native Qt (PySide6) desktop client for managing server-side Sieve mail filter scripts.

## Overview

- Connect to multiple ManageSieve servers in separate tabs
- STARTTLS, Direct TLS, and plain TCP with PLAIN, LOGIN, EXTERNAL, OAUTHBEARER, and XOAUTH2
- Saved connection profiles and optional system keyring password storage
- Sieve editor with syntax highlighting, server-side validation, diff view, and a Visual Rule Builder

## Screenshots

![Main window](screenshots/MainWindowConnected.PNG)

![Connection profiles](screenshots/Connect.PNG)

![Visual Rule Builder](screenshots/Rule%20Builder.PNG)

## Requirements

- Python 3.11+
- PySide6 6.5+

## Installation

### Linux (Debian, Ubuntu, Arch, Fedora)

```sh
curl -fsSL https://raw.githubusercontent.com/johannjdk/ManageSieve-GUI/main/scripts/install-linux.sh | sh
```

### From Source

```sh
pip install -r requirements.txt
python3 run_managesieve.py
```

Or install as a package:

```sh
pip install .
managesieve-gui
```

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## License

MIT
