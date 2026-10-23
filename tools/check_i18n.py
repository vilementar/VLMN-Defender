r"""Skaner pokrycia tlumaczen.

Zbiera **wszystkie** msgid potrzebne dla jezyka angielskiego i raportuje braki.
Obejmuje trzy zrodla tekstow:

1. literalne wywolania ``i18n.t("...")`` / ``i18n.plural(...)`` w kodzie,
2. dane katalogu tlumaczone **posrednio** (nazwy i opisy providerow DNS, nazwy
   i opisy regul ASR, nazwy paneli systemowych, etykiety transportu DNS),
3. tytuly/opisy/ryzyka opcji oraz nazwy grup i zakladek (kluczowane ID).

Uruchomienie::

    py -3.14 tools\check_i18n.py
    py -3.14 tools\check_i18n.py --strict   # kod wyjscia 1 przy brakach
"""

from __future__ import annotations

import argparse
import ast
import os
import pathlib
import sys

KORZEN = os.path.dirname(os.path.abspath(os.path.dirname(__file__)))
sys.path.insert(0, KORZEN)


def literalne_t(sciezka: pathlib.Path) -> list[tuple[int, str]]:
    """Wydobywa stalowe msgid z wywolania ``i18n.t(...)`` / ``t(...)``."""

    drzewo = ast.parse(sciezka.read_text(encoding="utf-8"), filename=str(sciezka))
    wyniki = []
    for wezel in ast.walk(drzewo):
        if not isinstance(wezel, ast.Call):
            continue
        funkcja = wezel.func
        nazwa = getattr(funkcja, "attr", None) or getattr(funkcja, "id", None)
        if nazwa not in ("t",):
            continue
        if not wezel.args:
            continue
        pierwszy = wezel.args[0]
        # scal sasiadujace literalы (konkatenacja niejawna)
        tekst = _stala_tekstowa(pierwszy)
        if tekst:
            wyniki.append((wezel.lineno, tekst))
    return wyniki


def _stala_tekstowa(wezel) -> str | None:
    if isinstance(wezel, ast.Constant) and isinstance(wezel.value, str):
        return wezel.value
    if isinstance(wezel, ast.BinOp) and isinstance(wezel.op, ast.Add):
        lewo = _stala_tekstowa(wezel.left)
        prawo = _stala_tekstowa(wezel.right)
        if lewo is not None and prawo is not None:
            return lewo + prawo
    return None


def zbierz_z_kodu() -> dict[str, list[str]]:
    msgid: dict[str, list[str]] = {}
    for podkatalog in ("sentinel",):
        for sciezka in sorted(pathlib.Path(KORZEN, podkatalog).rglob("*.py")):
            for _, tekst in literalne_t(sciezka):
                msgid.setdefault(tekst, []).append(sciezka.name)
    return msgid


def zbierz_dane() -> dict[str, str]:
    """Teksty z danych katalogu, ktore UI tlumaczy przez ``i18n.t(dane)``.

    Dane sa zbierane przy **jezyku polskim**, bo chodzi o msgid (tekst
    zrodlowy). Wlasnosci takie jak ``Encryption.label`` zwracaja juz tekst
    przetlumaczony, wiec przy aktywnym EN do listy trafialyby wyniki
    tlumaczenia zamiast kluczy.
    """

    from sentinel import i18n
    from sentinel.core import defender, dns, shell_ops
    from sentinel.core.catalog import CATEGORIES, ALL_OPTIONS

    poprzedni = i18n.lang()
    i18n.set_lang(i18n.PL)

    wymagane: dict[str, str] = {}
    for provider in dns.PROVIDERS:
        wymagane[provider.name] = "dns.PROVIDERS.name"
        wymagane[provider.summary] = "dns.PROVIDERS.summary"
    for enc in dns.Encryption:
        wymagane[enc.label] = "dns.Encryption.label"
    for rule in defender.ASR_RULES:
        wymagane[rule.name] = "defender.ASR_RULES.name"
        wymagane[rule.description] = "defender.ASR_RULES.description"
    for action in defender.AsrAction:
        wymagane[action.label] = "defender.AsrAction.label"
    for name, _target in shell_ops.PANELS:
        wymagane[name] = "shell_ops.PANELS"
    for category in CATEGORIES:
        wymagane[category.title] = f"category {category.id}.title"
        wymagane[category.subtitle] = f"category {category.id}.subtitle"
    for option in ALL_OPTIONS:
        wymagane[option.title] = f"option {option.id}.title"
        wymagane[option.description] = f"option {option.id}.description"
        wymagane[option.group] = f"option {option.id}.group"
        if option.risk_note:
            wymagane[option.risk_note] = f"option {option.id}.risk_note"

    i18n.set_lang(poprzedni)
    return wymagane


def main() -> int:
    parser = argparse.ArgumentParser(description="Sprawdza pokrycie tlumaczen EN")
    parser.add_argument("--strict", action="store_true", help="kod wyjscia 1 przy brakach")
    args = parser.parse_args()

    from sentinel import i18n
    from sentinel.i18n.tables import CATALOG_EN, GROUP_EN, MESSAGE_EN

    i18n.set_lang(i18n.EN)

    z_kodu = zbierz_z_kodu()
    z_danych = zbierz_dane()

    braki_msg: list[tuple[str, str]] = []
    for tekst, pliki in sorted(z_kodu.items()):
        if tekst not in MESSAGE_EN:
            braki_msg.append((tekst, ", ".join(sorted(set(pliki)))))

    # dane katalogu: opcje/grupy/kategorie sa kluczowane ID - sprawdzamy osobno
    braki_dane: list[tuple[str, str]] = []
    for tekst, zrodlo in sorted(z_danych.items()):
        if zrodlo.startswith("option ") or zrodlo.startswith("category "):
            continue  # kluczowane ID w CATALOG_EN / CATEGORY_EN
        if tekst not in MESSAGE_EN and tekst not in GROUP_EN:
            braki_dane.append((tekst, zrodlo))

    from sentinel.core.catalog import ALL_OPTIONS, CATEGORIES

    braki_katalog: list[str] = []
    for option in ALL_OPTIONS:
        wpis = CATALOG_EN.get(option.id) or {}
        for pole in ("title", "desc"):
            if not wpis.get(pole):
                braki_katalog.append(f"{option.id}.{pole}")
        if option.risky and not wpis.get("risk"):
            braki_katalog.append(f"{option.id}.risk")
        if option.group not in GROUP_EN:
            braki_katalog.append(f"group: {option.group}")
    from sentinel.i18n.tables import CATEGORY_EN

    for category in CATEGORIES:
        for pole in ("title", "subtitle"):
            if (category.id, pole) not in CATEGORY_EN:
                braki_katalog.append(f"category {category.id}.{pole}")

    print(f"msgid z kodu:            {len(z_kodu)}")
    print(f"  brak w MESSAGE_EN:     {len(braki_msg)}")
    print(f"tekstow z danych:        {len(z_danych)}")
    print(f"  brak tlumaczenia:      {len(braki_dane)}")
    print(f"braki w katalogu (ID):   {len(braki_katalog)}")
    print()

    if braki_msg:
        print("--- BRAKI w komunikatach kodu ---")
        for tekst, pliki in braki_msg[:60]:
            pokaz = tekst.replace("\n", "\\n")
            if len(pokaz) > 96:
                pokaz = pokaz[:93] + "..."
            print(f"  [{pliki}] {pokaz!r}")
        if len(braki_msg) > 60:
            print(f"  ... i jeszcze {len(braki_msg) - 60}")
    if braki_dane:
        print("--- BRAKI w danych ---")
        for tekst, zrodlo in braki_dane[:40]:
            pokaz = tekst.replace("\n", "\\n")
            if len(pokaz) > 90:
                pokaz = pokaz[:87] + "..."
            print(f"  [{zrodlo}] {pokaz!r}")
    if braki_katalog:
        print("--- BRAKI w katalogu ---")
        for wpis in braki_katalog[:40]:
            print(f"  {wpis}")

    razem = len(braki_msg) + len(braki_dane) + len(braki_katalog)
    print()
    if razem == 0:
        print("Pokrycie tlumaczen: kompletne.")
        return 0
    print(f"RAZEM brakow: {razem}")
    return 1 if args.strict else 0


if __name__ == "__main__":
    raise SystemExit(main())