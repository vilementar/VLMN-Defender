r"""Generuje ``assets/vlmn.ico`` z pliku ``assets/app-icon.png``.

Źródłem jest ``project sentinel.png`` (1024×1024, RGBA z przezroczystym tłem),
skopiowany do repozytorium jako ``assets/app-icon.png``. Ikona jest potrzebna
w formacie ``.ico``, bo PyInstaller osadza ją w nagłówku PE — plik PNG nie
zadziała jako ikona pliku wykonywalnego.

Zawiera wiele rozmiarów (16–256 px), bo Windows dobiera je zależnie od
kontekstu: pasek zadań, alt-tab, eksplorator, panel sterowania.

Użycie::

    py -3.14 tools\make_icon.py
    py -3.14 tools\make_icon.py --source "ścieżka\do\obrazu.png"
"""

from __future__ import annotations

import argparse
import os
import sys

from PIL import Image

KORZEN = os.path.dirname(os.path.abspath(os.path.dirname(__file__)))
KATALOG = os.path.join(KORZEN, "assets")

ZRODLO = os.path.join(KATALOG, "app-icon.png")
CEL_ICO = os.path.join(KATALOG, "vlmn.ico")
CEL_PODGLAD = os.path.join(KATALOG, "app-icon-256.png")

# Rozmiary wymagane przez Windows dla pliku .ico.
ROZMIARY = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)

# Format .ico nie przechowuje obrazów większych niż 256×256 jako bitmap,
# więc większe źródło jest skalowane w dół przed wygenerowaniem wariantów.
MAKS = 256


def przyszykuj(zrodlo: str) -> Image.Image:
    """Wczytuje obraz i przygotowuje go do eksportu na ikonę.

    Przezroczystość jest zachowana — bez niej ikona na pasku zadań miałaby
    czarne tło zamiast kształtu znaku.
    """

    obraz = Image.open(zrodlo)
    if obraz.mode != "RGBA":
        obraz = obraz.convert("RGBA")

    kwadrat = min(obraz.size)
    if obraz.size[0] != obraz.size[1]:
        # Wyśrodkowane przycięcie do kwadratu — ikona musi być kwadratowa.
        lewo = (obraz.size[0] - kwadrat) // 2
        gora = (obraz.size[1] - kwadrat) // 2
        obraz = obraz.crop((lewo, gora, lewo + kwadrat, gora + kwadrat))

    if kwadrat > MAKS:
        obraz = obraz.resize((MAKS, MAKS), Image.Resampling.LANCZOS)
    return obraz


def main() -> int:
    parser = argparse.ArgumentParser(description="Generuje ikonę aplikacji (.ico)")
    parser.add_argument("--source", default=ZRODLO, help="ścieżka do obrazu źródłowego (PNG)")
    args = parser.parse_args()

    if not os.path.isfile(args.source):
        sys.stderr.write(
            f"brak pliku źródłowego: {args.source}\n"
            "Umieść obraz PNG w assets\\app-icon.png albo wskaż go przez --source.\n"
        )
        return 1

    os.makedirs(KATALOG, exist_ok=True)
    obraz = przyszykuj(args.source)

    warianty = [obraz.resize((r, r), Image.Resampling.LANCZOS) for r in ROZMIARY]
    warianty[-1].save(
        CEL_ICO,
        format="ICO",
        sizes=[(r, r) for r in ROZMIARY],
        append_images=warianty[:-1],
    )
    obraz.resize((256, 256), Image.Resampling.LANCZOS).save(CEL_PODGLAD, format="PNG")

    print(f"źródło: {args.source} ({obraz.size[0]}×{obraz.size[1]})")
    print(f"zapisano: {CEL_ICO} ({os.path.getsize(CEL_ICO)} bajtów, {len(ROZMIARY)} rozmiarów)")
    print(f"podgląd:  {CEL_PODGLAD} ({os.path.getsize(CEL_PODGLAD)} bajtów)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())