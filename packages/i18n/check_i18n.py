"""Verify i18n key parity, placeholder consistency, and backend error-key coverage (D01 §8, D08 §2.11)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EN_PATH = ROOT / "packages" / "i18n" / "en.json"
AM_PATH = ROOT / "packages" / "i18n" / "am.json"

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)(?:,|\})")


def _placeholders(text: str) -> set[str]:
    return set(_PLACEHOLDER_RE.findall(text))


def main() -> int:
    en = json.loads(EN_PATH.read_text(encoding="utf-8"))
    am = json.loads(AM_PATH.read_text(encoding="utf-8"))

    missing_in_am = sorted(set(en) - set(am))
    missing_in_en = sorted(set(am) - set(en))
    if missing_in_am or missing_in_en:
        print(f"Missing in am.json: {missing_in_am}", file=sys.stderr)
        print(f"Missing in en.json: {missing_in_en}", file=sys.stderr)
        return 1

    errors: list[str] = []
    for key, en_val in en.items():
        am_val = am[key]
        if not isinstance(en_val, str) or not en_val.strip():
            errors.append(f"Empty en value for {key}")
        if not isinstance(am_val, str) or not am_val.strip():
            errors.append(f"Empty am value for {key}")
        if _placeholders(str(en_val)) != _placeholders(str(am_val)):
            errors.append(f"Placeholder mismatch for {key}")

    # Verify every backend ErrorCode message_key exists in en/am
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.errors import error_message_keys

    for err_key in error_message_keys():
        if err_key not in en:
            errors.append(f"Missing backend error key in en.json: {err_key}")

    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 1

    print(f"i18n check passed: {len(en)} keys verified in en.json and am.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
