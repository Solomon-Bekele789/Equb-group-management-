"""Generate CSS custom properties and Dart ThemeData tokens from tokens.json (D01 §3)."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOKENS_PATH = ROOT / "packages" / "design-tokens" / "tokens.json"
WEB_CSS_PATH = ROOT / "frontend" / "src" / "styles" / "tokens.css"
MOBILE_DART_PATH = ROOT / "mobile" / "lib" / "core" / "theme" / "app_tokens.dart"


def _kebab(name: str) -> str:
    return re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", name).lower()


def _dart_hex(hex_color: str) -> str:
    return f"Color(0xFF{hex_color.lstrip('#').upper()})"


def generate_css(tokens: dict) -> str:
    lines = [
        "/* Generated from packages/design-tokens/tokens.json — do not edit by hand. */",
        ":root {",
        f"  --font-sans: {tokens['typography']['fontFamily']};",
    ]
    for name, val in tokens["colors"]["light"].items():
        lines.append(f"  --color-{_kebab(name)}: {val};")
    for s in tokens["spacing"]:
        lines.append(f"  --space-{s}: {s}px;")
    for k, v in tokens["radius"].items():
        lines.append(f"  --radius-{_kebab(k)}: {v}px;")
    lines.append("}")
    lines.append("")
    lines.append(':root[data-theme="dark"], .dark {')
    for name, val in tokens["colors"]["dark"].items():
        lines.append(f"  --color-{_kebab(name)}: {val};")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def generate_dart(tokens: dict) -> str:
    lines = [
        "// Generated from packages/design-tokens/tokens.json — do not edit by hand.",
        "import 'package:flutter/material.dart';",
        "",
        "class AppColorTokens {",
    ]
    for name in tokens["colors"]["light"]:
        lines.append(f"  final Color {name};")
    lines.append("")
    lines.append("  const AppColorTokens({")
    for name in tokens["colors"]["light"]:
        lines.append(f"    required this.{name},")
    lines.append("  });")
    lines.append("")
    for mode in ("light", "dark"):
        lines.append(f"  static const {mode} = AppColorTokens(")
        for name, val in tokens["colors"][mode].items():
            lines.append(f"    {name}: {_dart_hex(val)},")
        lines.append("  );")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    tokens = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
    WEB_CSS_PATH.parent.mkdir(parents=True, exist_ok=True)
    MOBILE_DART_PATH.parent.mkdir(parents=True, exist_ok=True)
    WEB_CSS_PATH.write_text(generate_css(tokens), encoding="utf-8")
    MOBILE_DART_PATH.write_text(generate_dart(tokens), encoding="utf-8")
    print(f"Generated {WEB_CSS_PATH} and {MOBILE_DART_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
