r"""Pre-commit check: fail if any tracked file contains a real secret value.

Detects (and rejects) committed secrets without printing them:
- Gemini API keys: AIza[0-9A-Za-z_-]{20,}
- Groq keys: gsk_[A-Za-z0-9]{16,}
- OpenRouter keys: sk-or-v1-[0-9a-f]{20,}
- Generic long bearer tokens/API keys: Bearer [A-Za-z0-9_-]{32,}
- Direct secret-value assignments: GEMINI_API_KEY=, GROQ_API_KEY=,
  OPENROUTER_API_KEY= followed by a non-empty value

Allowed (never flagged):
- Empty placeholder values in .env.example: GEMINI_API_KEY=, etc.
- The documented DATABASE_URL placeholder user:password@localhost:5432/twiggy
- Detection-regex documentation inside test files (e.g. r"AIza...")

Usage:
    .\.venv\Scripts\python.exe scripts/check_secrets.py        # tracked files
    .\.venv\Scripts\python.exe scripts/check_secrets.py --all  # include untracked files too
Exit code 1 if a real secret is found; 0 otherwise. Nothing secret is printed.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

KEY_PATTERNS = [
    ("gemini_api_key", re.compile(r"AIza[0-9A-Za-z_-]{20,}")),
    ("groq_api_key", re.compile(r"gsk_[A-Za-z0-9]{16,}")),
    ("openrouter_api_key", re.compile(r"sk-or-v1-[0-9a-f]{20,}")),
    ("bearer_token", re.compile(r"Bearer\s+[A-Za-z0-9_-]{32,}")),
    ("generic_long_key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
]

SECRET_ASSIGN_PATTERN = re.compile(
    r"(GEMINI_API_KEY|GROQ_API_KEY|OPENROUTER_API_KEY)\s*=\s*[\"']?([^\"'\s,)]+)[\"']?"
)

# Files/lines that are intentionally allowed to contain detection patterns
# (they contain regex literals or docstrings, never real secrets).
ALLOWED_SNIPPETS = [
    "r\"AIza[0-9A-Za-z_-]{20,}\"",
    "r'AIza[0-9A-Za-z_-]{20,}'",
    "AIza...\",  # Gemini-style keys",
    "sk-[A-Za-z0-9]{20,}\",  # OpenRouter-style keys",
    "gsk_[A-Za-z0-9]{20,}\",  # Groq-style keys",
]


def is_detection_snippet(line: str) -> bool:
    return any(s in line for s in ALLOWED_SNIPPETS)


def secret_assignment_has_real_value(line: str) -> bool:
    """Return True if a secret variable is assigned a real (non-empty) value.

    Obviously fake test fixtures ("abc123", "fake-groq", "not-used", ...) are
    allowed so unit tests can exercise env parsing without tripping the check.
    Backslashes are stripped first so that escaped quotes in Python string
    literals (e.g. GEMINI_API_KEY=\"abc123\") are handled correctly.
    """
    # Strip backslashes so escaped quotes in Python strings don't break parsing.
    clean_line = line.replace("\\", "")
    m = SECRET_ASSIGN_PATTERN.search(clean_line)
    if not m:
        return False
    value = m.group(2).strip().rstrip(",):]}")
    if not value:
        return False
    # Real API keys contain digits, dashes, or underscores; plain English
    # words (e.g. "followed" in docstrings) are not secrets.
    if value.isalpha() and len(value) <= 12:
        return False
    lowered = value.lower()
    fake_markers = (
        "fake", "test", "placeholder", "example", "not-used", "unused",
        "dummy", "abc123", "your-key", "insert-key", "changeme",
    )
    return not any(marker in lowered for marker in fake_markers)


def scan_text(path: Path, text: str) -> list[tuple[str, str]]:
    findings: list[tuple[str, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if is_detection_snippet(line):
            continue
        for _name, pat in KEY_PATTERNS:
            if pat.search(line):
                findings.append((path.as_posix(), f"line {lineno}: key pattern"))
                break
        if secret_assignment_has_real_value(line):
            findings.append((path.as_posix(), f"line {lineno}: secret value assigned"))
    return findings


def tracked_files() -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, cwd=ROOT
    )
    if result.returncode != 0:
        return []
    return [ROOT / p for p in result.stdout.splitlines() if p]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scan tracked files for committed secrets (values never printed)."
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="also scan untracked files (excluding .git, node_modules, .venv)",
    )
    args = parser.parse_args()

    files = tracked_files() if not args.all else list(ROOT.rglob("*"))
    findings: list[tuple[str, str]] = []

    for path in files:
        if not path.is_file():
            continue
        if any(part in {".git", "node_modules", ".venv", "__pycache__"} for part in path.parts):
            continue
        # skip binaries
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".ico", ".pyc"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        findings.extend(scan_text(path, text))

    if findings:
        print(f"SECRET CHECK FAILED: {len(findings)} possible secret(s) found:")
        for path, detail in findings:
            print(f"  {path}: {detail}")
        print("\nDo NOT commit real secrets. Move them to .env (gitignored) and remove from history.")
        return 1
    print("check_secrets: OK — no secrets found in tracked files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
