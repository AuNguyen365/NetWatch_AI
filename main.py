"""Điểm khởi chạy chính cho NetWatch AI (python main.py ...)."""

from __future__ import annotations

import sys
from pathlib import Path

# Cho phép chạy trực tiếp `python main.py` mà không cần `pip install -e .`
SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from netwatch.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
