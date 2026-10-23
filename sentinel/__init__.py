"""VLMN Project Sentinel.

Narzedzie do prywatnosci, bezpieczenstwa i optymalizacji Windows 10/11.
Kod odtworzony z ``VLMN_Defender.pyc`` (PyInstaller, Python 3.14, PyQt6)
i przepisany od podstaw: warstwa systemowa oddzielona od UI, wszystkie
wolania zewnetrzne bez ``shell=True``, obsluga bledow i wycofywania zmian.
"""

APP_NAME = "VLMN Project Sentinel"
APP_SHORT = "Project Sentinel"
APP_VERSION = "2.0"
APP_AUTHOR = "Vilementar"
APP_ID = "VLMN.ProjectSentinel"
MUTEX_NAME = "VLMN_ProjectSentinel_SingleInstance"
VENDOR_DIR = "VLMN Project Sentinel"

__version__ = APP_VERSION
__all__ = [
    "APP_NAME",
    "APP_SHORT",
    "APP_VERSION",
    "APP_AUTHOR",
    "APP_ID",
    "MUTEX_NAME",
    "VENDOR_DIR",
]
