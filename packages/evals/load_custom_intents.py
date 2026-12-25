r"""Load extra eval intents from data/custom/*.json (Part 3 extension).

Files use the same format as data/intents.json: a JSON array of
{"id", "profile", "text", "expect"} objects (a single object or an
{"intents": [...]} wrapper is also accepted). Custom intents are appended
to the 40 sample intents by the harness, so they run alongside them.

Usage:
    .\.venv\Scripts\python.exe -m packages.evals.run_intents   # includes custom by default
    .\.venv\Scripts\python.exe -m packages.evals.run_intents --no-custom
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CUSTOM_DIR = ROOT / "data" / "custom"


def _normalize(raw: dict, fallback_id: int) -> dict:
    intent = dict(raw)
    intent.setdefault("id", fallback_id)
    intent.setdefault("profile", {})
    intent.setdefault("text", "")
    intent.setdefault("expect", {})
    return intent


def load_custom_intents(custom_dir: Path | str | None = None) -> list[dict]:
    """Load all *.json intents under data/custom/, ordered by filename."""
    directory = Path(custom_dir) if custom_dir is not None else DEFAULT_CUSTOM_DIR
    if not directory.is_dir():
        return []
    intents: list[dict] = []
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("intents"), list):
            items = data["intents"]
        elif isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = [data]
        else:
            raise ValueError(f"{path}: expected a JSON array of intents")
        for item in items:
            if not isinstance(item, dict):
                raise ValueError(f"{path}: each intent must be an object")
            intents.append(_normalize(item, fallback_id=1000 + len(intents) + 1))
    return intents


if __name__ == "__main__":
    loaded = load_custom_intents()
    print(f"loaded {len(loaded)} custom intents")
    for intent in loaded:
        print(intent.get("id"), intent.get("text"))
