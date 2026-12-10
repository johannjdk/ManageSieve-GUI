#!/usr/bin/env python3
"""Build the static GitHub Pages site from docs/ with automatic version substitution."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil


def read_pyproject_version(project_root: Path) -> str:
    content = (project_root / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version = "([^"]+)"$', content, re.MULTILINE)
    if not match:
        raise ValueError("Could not find version in pyproject.toml")
    return match.group(1)


def resolve_version(project_root: Path, explicit_version: str | None) -> str:
    if explicit_version:
        return explicit_version.lstrip("v")
    ref_name = os.environ.get("GITHUB_REF_NAME", "")
    if os.environ.get("GITHUB_REF_TYPE") == "tag" and ref_name.startswith("v"):
        return ref_name[1:]
    return read_pyproject_version(project_root)


def build_site(project_root: Path, output_dir: Path, version: str) -> None:
    docs_dir = project_root / "docs"
    if not docs_dir.is_dir():
        raise FileNotFoundError(f"Website source directory not found: {docs_dir}")

    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    for src in docs_dir.rglob("*"):
        if src.is_dir():
            continue
        rel = src.relative_to(docs_dir)
        dst = output_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() in {".html", ".htm", ".css", ".txt", ".xml"}:
            text = src.read_text(encoding="utf-8").replace("{{VERSION}}", version)
            dst.write_text(text, encoding="utf-8")
        else:
            shutil.copy2(src, dst)

    # Copy shared assets referenced by docs/ pages
    icon_src = project_root / "assets" / "managesieve-gui.png"
    if icon_src.is_file():
        icon_dst = output_dir / "assets" / "managesieve-gui.png"
        icon_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(icon_src, icon_dst)

    screenshots_src = project_root / "screenshots"
    if screenshots_src.is_dir():
        shutil.copytree(screenshots_src, output_dir / "screenshots", dirs_exist_ok=True)

    # Disable Jekyll processing on GitHub Pages
    (output_dir / ".nojekyll").write_text("", encoding="utf-8")


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Build ManageSieve GUI static website.")
    parser.add_argument(
        "--output",
        type=Path,
        default=project_root / "build" / "pages",
        help="Output directory for the built site (default: build/pages)",
    )
    parser.add_argument(
        "--version",
        help="Override version string (default: tag version or pyproject.toml)",
    )
    args = parser.parse_args()

    version = resolve_version(project_root, args.version)
    build_site(project_root, args.output, version)
    print(f"Built GitHub Pages site for version {version} in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
