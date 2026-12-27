#!/usr/bin/env python3
"""Verify that no forbidden binary artifacts are tracked in git."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# File extensions that must never be committed. Keep the list sorted.
FORBIDDEN_EXTENSIONS = (
    ".7z",
    ".a",
    ".bin",
    ".bz2",
    ".ckpt",
    ".class",
    ".db",
    ".db3",
    ".dll",
    ".dylib",
    ".gz",
    ".h5",
    ".hdf5",
    ".joblib",
    ".mlmodel",
    ".npz",
    ".npy",
    ".onnx",
    ".pb",
    ".pickle",
    ".pkl",
    ".pt",
    ".pth",
    ".rar",
    ".sqlite",
    ".sqlite3",
    ".tar",
    ".tgz",
    ".tflite",
    ".wasm",
    ".weights",
    ".xz",
    ".zip",
)

# Files that should be inspected with a binary heuristic because the extension
# alone may not be conclusive.
BINARY_HEURISTIC_PATHS = ("package-lock.json",)  # large JSON file that should still be ASCII

BINARY_THRESHOLD = 0.30  # proportion of non-text bytes to consider "binary"


def _git_ls_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files"],
        check=True,
        capture_output=True,
        text=True,
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _contains_binary_data(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            block = handle.read(8192)
    except OSError:
        return False

    if not block:
        return False

    # Early exit if we detect a null byte which is rarely present in text files.
    if b"\x00" in block:
        return True

    # Compute ratio of bytes outside the printable ASCII range.
    text_bytes = sum(32 <= byte <= 126 or byte in (9, 10, 13) for byte in block)
    return (len(block) - text_bytes) / len(block) > BINARY_THRESHOLD


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    os.chdir(repo_root)

    tracked_files = _git_ls_files()
    forbidden = []
    heuristic_hits = []

    for relative in tracked_files:
        path = repo_root / relative
        lower = path.suffix.lower()
        if lower in FORBIDDEN_EXTENSIONS:
            forbidden.append(relative)
            continue

        if relative in BINARY_HEURISTIC_PATHS and _contains_binary_data(path):
            heuristic_hits.append(relative)
            continue

        # Run the heuristic on every file without an extension as a safeguard.
        if not path.suffix and _contains_binary_data(path):
            heuristic_hits.append(relative)

    if forbidden or heuristic_hits:
        print("Binary artifacts detected. Please remove these tracked files before committing:\n")
        for relative in sorted(forbidden):
            print(f" - {relative} (forbidden extension)")
        for relative in sorted(heuristic_hits):
            print(f" - {relative} (binary content detected)")
        return 1

    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    sys.exit(main())
