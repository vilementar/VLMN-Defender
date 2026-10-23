"""Skrypt startowy do uruchamiania ze zrodel (bez builda PyInstaller).

Uruchom:  py -3.14 run.py
Raport:    py -3.14 run.py --report
Bez admin: py -3.14 run.py --no-elevate
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sentinel.app import main

if __name__ == "__main__":
    raise SystemExit(main())