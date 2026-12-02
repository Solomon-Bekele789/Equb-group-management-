"""Generate web JSON locales and Flutter ARB files from packages/i18n/{en,am}.json (D01 §8)."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
I18N_DIR = ROOT / "packages" / "i18n"
WEB_LOCALES = ROOT / "frontend" / "src" / "i18n" / "locales"
MOBILE_L10N = ROOT / "mobile" / "lib" / "core" / "l10n"


def _to_arb_key(dot_key: str) -> str:
    parts = re.split(r"[._-]", dot_key)
    head = parts[0].lower()
    tail = "".join(p[:1].upper() + p[1:] for p in parts[1:] if p)
    return head + tail


def main() -> int:
    WEB_LOCALES.mkdir(parents=True, exist_ok=True)
    MOBILE_L10N.mkdir(parents=True, exist_ok=True)

    for lang in ("en", "am"):
        src = json.loads((I18N_DIR / f"{lang}.json").read_text(encoding="utf-8"))
        # Web consumes direct key->string JSON
        (WEB_LOCALES / f"{lang}.json").write_text(
            json.dumps(src, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        # Mobile ARB uses camelCase identifiers
        arb: dict[str, str] = {"@@locale": lang}
        for key, val in src.items():
            arb[_to_arb_key(key)] = val
        (MOBILE_L10N / f"app_{lang}.arb").write_text(
            json.dumps(arb, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    print(f"Generated web locales in {WEB_LOCALES} and Flutter ARBs in {MOBILE_L10N}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
