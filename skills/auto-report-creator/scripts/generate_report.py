#!/usr/bin/env python3
"""Entry point for the auto-report-creator skill.

Usage:
    python3 scripts/generate_report.py <chat-file|-> [options]

Run with --help for the full option list.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from chatreport.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
