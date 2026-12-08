#!/usr/bin/env python3
"""Entry point: python3 -I audit.py <init|setup|fetch|report|chart|create-request|reply> [options]

Run with -I (isolated mode); the package next to this file is added to the path explicitly.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app_store_audit.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
