r"""Przygotowuje dołączony playbook: usuwa markę i pliki niepotrzebne w repo.

Instalator czyta playbook z ``assets/playbook``. Ten skrypt bierze materiały
źródłowe (``_xos_extract/XOS_full``) i zapisuje **wersję gotową do wysyłki**:

* teksty przechodzą przez :func:`sentinel.core.installer.apply_brand_replacements`,
* nazwy plików są mapowane tak samo jak przy eksporcie,
* tapeta i skrypty ją ustawiające są pomijane (opcja została usunięta),
* ``playbook.conf`` i ``playbook.png`` (pliki kreatora AME) nie są kopiowane,
  bo instalator ich nie używa.

Skrypt jest jednorazowy: po wygenerowaniu ``assets/playbook`` nie trzeba go
uruchamiać przy każdym buildzie.
"""

from __future__ import annotations

import os
import shutil
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sentinel.core import installer  # noqa: E402

SOURCE = os.path.join(ROOT, "_xos_extract", "XOS_full")
TARGET = os.path.join(ROOT, "assets", "playbook")
SKIP = {"playbook.conf", "playbook.png"}

#: Akcje, które po usunięciu starej marki nie mają już treści i nie mogą
#: trafić do playbooka. ``SupportURL`` wskazywał na zaproszenie Discord
#: autora oryginału — po rebrandzie zostałaby pusta wartość w rejestrze.
DROP_LINES = (
    "value: 'SupportURL', type: REG_SZ, data: ''",
)


def read_text(path: str) -> str:
    """Czyta plik tekstowy, tolerując BOM i kodowania OEM."""

    raw = open(path, "rb").read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    for encoding in ("utf-8", "cp1250", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def main() -> int:
    if not os.path.isdir(SOURCE):
        print(f"brak materiałów źródłowych: {SOURCE}")
        return 1

    if os.path.isdir(TARGET):
        shutil.rmtree(TARGET)
    os.makedirs(TARGET)

    written = 0
    skipped = 0
    for base, _dirs, files in os.walk(SOURCE):
        for name in files:
            full = os.path.join(base, name)
            relative = os.path.relpath(full, SOURCE).replace("\\", "/")
            if relative in SKIP or installer.is_excluded_path(relative):
                skipped += 1
                continue

            parts = [installer.FILENAME_RENAMES.get(part, part) for part in relative.split("/")]
            destination = os.path.join(TARGET, *parts)
            os.makedirs(os.path.dirname(destination), exist_ok=True)

            if os.path.splitext(name)[1].lower() in installer.TEXT_SUFFIXES:
                text, _ = installer.apply_brand_replacements(read_text(full))
                if any(marker in text for marker in DROP_LINES):
                    text = "\n".join(
                        line
                        for line in text.splitlines()
                        if not any(marker in line for marker in DROP_LINES)
                    ) + "\n"
                with open(destination, "w", encoding="utf-8", newline="\r\n") as handle:
                    handle.write(text)
            else:
                shutil.copy2(full, destination)
            written += 1

    print(f"zapisano {written} plików, pominięto {skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
