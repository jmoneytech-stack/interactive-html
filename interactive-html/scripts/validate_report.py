#!/usr/bin/env python3
"""Validate interactive-html report JSON.

Usage:
    python3 scripts/validate_report.py assets/sample-report.json
    cat report.json | python3 scripts/validate_report.py -
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from render_report import validate_report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate interactive-html report JSON.")
    parser.add_argument("data", help="Path to report JSON, or '-' for stdin.")
    args = parser.parse_args(argv)

    raw = sys.stdin.read() if args.data == "-" else Path(args.data).read_text(encoding="utf-8")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"invalid JSON: {e}", file=sys.stderr)
        return 2

    errors = validate_report(data)
    if errors:
        for error in errors:
            print(f"validation error: {error}", file=sys.stderr)
        return 2

    print("Report data is valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
