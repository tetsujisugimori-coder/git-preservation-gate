#!/usr/bin/env python3
"""Build the standalone EAM25 manager from fixed UTF-8 sources."""

import argparse
import json
from pathlib import Path


def build(source: Path) -> bytes:
    template = (source / "index.template.html").read_text(encoding="utf-8")
    fixtures = json.loads((source / "cases.json").read_text(encoding="utf-8"))["cases"]
    replacements = {
        "CSS": (source / "style.css").read_text(encoding="utf-8"),
        "ENGINE": (source / "engine.js").read_text(encoding="utf-8"),
        "CASES": "const EAM25_CASES = " + json.dumps(fixtures, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";",
        "UI": (source / "ui.js").read_text(encoding="utf-8"),
    }
    for name, content in replacements.items():
        token = f"<!-- EAM25:{name} -->"
        if template.count(token) != 1:
            raise ValueError(f"Expected one placeholder for {name}")
        template = template.replace(token, content.rstrip("\n"), 1)
    return template.encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build(Path(__file__).resolve().parent))
