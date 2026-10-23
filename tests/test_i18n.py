r"""Testy internacjonalizacji.

Wymaganie: jezyk jest wykrywany z **jezyka interfejsu uzytkownika Windows**.
Polski -> cala aplikacja po polsku. Kazdy inny jezyk -> angielski (aplikacja
nie ma innych tlumaczen, wiec angielski jest bezpiecznym fallbackiem zamiast
zostawiania mieszanki jezykowej).

Uwaga: ``conftest.py`` wymusza jezyk polski dla wszystkich testow, zeby
asercje na konkretnych komunikatach byly stabilne niezaleznie od systemu.
Testy ponizej przelaczaja jezyk jawnie i przywracaja stan na koncu.
"""

from __future__ import annotations

import ast
import pathlib
import re

import pytest

from sentinel import i18n
from sentinel.core import catalog, defender, dns, shell_ops
from sentinel.i18n.tables import CATALOG_EN, CATEGORY_EN, GROUP_EN, MESSAGE_EN

KORZEN = pathlib.Path(__file__).resolve().parent.parent

EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\uFE0F]")
POLE_FORMATU = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)(?::[^}]*)?\}")


@pytest.fixture()
def jezyk():
    """Przelacza jezyk i przywraca poprzedni (takze przy bledzie testu)."""

    poprzedni = i18n.lang()
    yield i18n
    i18n.set_lang(poprzedni)


# --------------------------------------------------------------------------- #
# Wykrywanie jezyka systemu
# --------------------------------------------------------------------------- #


def test_polski_lcid_daje_jezyk_polski(monkeypatch):
    """LCID 1045 (0x0415) = jezyk polski."""

    monkeypatch.setattr(i18n, "_ui_language_lcid", lambda: 1045)
    assert i18n.detect_language() == i18n.PL


def test_angielski_lcid_daje_angielski(monkeypatch):
    monkeypatch.setattr(i18n, "_ui_language_lcid", lambda: 1033)  # en-US
    assert i18n.detect_language() == i18n.EN


@pytest.mark.parametrize("lcid", [1031, 1036, 1041, 1049, 3082, 2057, 1046])
def test_inne_jezyki_daja_angielski(monkeypatch, lcid):
    """Niemiecki, francuski, japonski, rosyjski, hiszpanski... -> angielski."""

    monkeypatch.setattr(i18n, "_ui_language_lcid", lambda: lcid)
    assert i18n.detect_language() == i18n.EN


def test_brak_danych_o_jezyku_daje_angielski(monkeypatch):
    """Gdy API nie odpowiada (LCID 0), fallback musi byc okreslony."""

    monkeypatch.setattr(i18n, "_ui_language_lcid", lambda: 0)
    assert i18n.detect_language() == i18n.EN


def test_wariant_regionalny_polskiego_jest_rozpoznawany():
    """Kod glownego jezyka to mlodsze 10 bitow LCID - warianty tez sa polskie."""

    assert i18n._lcid_is_polish(0x0415) is True  # pl-PL
    assert i18n._lcid_is_polish(0) is False
    assert i18n._lcid_is_polish(1033) is False


def test_zmienna_srodowiskowa_wymusza_jezyk(monkeypatch):
    """``SENTINEL_LANG`` pozwala przetestowac oba jezyki na jednym systemie."""

    monkeypatch.setenv("SENTINEL_LANG", "en")
    i18n.reset_lang()
    assert i18n.lang() == i18n.EN

    monkeypatch.setenv("SENTINEL_LANG", "pl")
    i18n.reset_lang()
    assert i18n.lang() == i18n.PL

    monkeypatch.setenv("SENTINEL_LANG", "nierealny")
    i18n.reset_lang()
    assert i18n.lang() in (i18n.PL, i18n.EN)


def test_set_lang_odrzuca_nieobslugiwany_jezyk(jezyk):
    with pytest.raises(ValueError):
        jezyk.set_lang("de")


# --------------------------------------------------------------------------- #
# Zachowanie t()
# --------------------------------------------------------------------------- #


def test_t_zwraca_tekst_zrodlowy_po_polsku(jezyk):
    jezyk.set_lang(jezyk.PL)
    assert jezyk.t("Włącz") == "Włącz"
    assert jezyk.t("nieprzetłumaczalny komunikat") == "nieprzetłumaczalny komunikat"


def test_t_zwraca_tlumaczenie_po_angielsku(jezyk):
    jezyk.set_lang(jezyk.EN)
    assert jezyk.t("Włącz") == "Enable"
    assert jezyk.t("Wyłącz") == "Disable"


def test_t_podstawia_zmienne_w_obu_jezykach(jezyk):
    jezyk.set_lang(jezyk.PL)
    assert jezyk.t("Zakończono: {ok} pomyślnie", ok=5) == "Zakończono: 5 pomyślnie"
    jezyk.set_lang(jezyk.EN)
    assert jezyk.t("Zakończono: {ok} pomyślnie", ok=5) == "Finished: 5 succeeded"


def test_brak_tlumaczenia_nie_produkuje_pustego_napisu(jezyk):
    """Kluczowa wlasnosc: nigdy nie pokazujemy pustego stringa ani klucza."""

    jezyk.set_lang(jezyk.EN)
    tekst = "To zdanie celowo nie ma tłumaczenia"
    assert jezyk.t(tekst) == tekst


def test_zle_zmienne_nie_wywracaja_aplikacji(jezyk):
    """``str.format`` z brakujacym kluczem nie moze przerwac pracy UI."""

    jezyk.set_lang(jezyk.PL)
    assert jezyk.t("Zakończono: {ok} pomyślnie") == "Zakończono: {ok} pomyślnie"


def test_znaczniki_formatu_sa_spojne_miedzy_jezykami():
    """``{nazwa}`` musi wystepowac w obu wersjach - inaczej ``format()`` sie
    wysypie albo zgubi dane (np. liczbe opcji w komunikacie)."""

    niespojne = []
    for pl, en in MESSAGE_EN.items():
        pola_pl = set(POLE_FORMATU.findall(pl))
        pola_en = set(POLE_FORMATU.findall(en))
        if pola_pl != pola_en:
            niespojne.append((pl[:48], sorted(pola_pl), sorted(pola_en)))
    assert not niespojne, niespojne[:6]


# --------------------------------------------------------------------------- #
# Pokrycie tlumaczen
# --------------------------------------------------------------------------- #


def test_kazda_opcja_ma_angielski_tytul_i_opis():
    for option in catalog.ALL_OPTIONS:
        wpis = CATALOG_EN.get(option.id) or {}
        assert wpis.get("title"), f"{option.id}: brak angielskiego tytulu"
        assert wpis.get("desc"), f"{option.id}: brak angielskiego opisu"


def test_kazda_opcja_ryzykowna_ma_angielskie_ostrzezenie():
    for option in catalog.ALL_OPTIONS:
        if option.risky and option.risk_note:
            assert (CATALOG_EN.get(option.id) or {}).get("risk"), f"{option.id}: brak tlumaczenia ryzyka"


def test_kazda_grupa_ma_tlumaczenie():
    grupy = {option.group for option in catalog.ALL_OPTIONS}
    brak = sorted(grupa for grupa in grupy if grupa not in GROUP_EN)
    assert not brak, brak


def test_kazda_kategoria_ma_tytul_i_podtytul():
    for category in catalog.CATEGORIES:
        assert (category.id, "title") in CATEGORY_EN, category.id
        assert (category.id, "subtitle") in CATEGORY_EN, category.id


def test_klucze_katalogu_wskazuja_na_istniejace_opcje():
    """Literowka w identyfikatorze oznaczałaby opcje wiecznie po polsku."""

    bledne = sorted(oid for oid in CATALOG_EN if oid not in catalog.OPTIONS_BY_ID)
    assert not bledne, bledne


def test_nazwy_providerow_dns_maja_tlumaczenie():
    for provider in dns.PROVIDERS:
        assert provider.name in MESSAGE_EN, provider.id
        assert provider.summary in MESSAGE_EN, provider.id


def test_nazwy_regul_asr_maja_tlumaczenie():
    for rule in defender.ASR_RULES:
        assert rule.name in MESSAGE_EN, rule.key
        assert rule.description in MESSAGE_EN, rule.key


def test_panele_systemowe_maja_tlumaczenie():
    for name, _target in shell_ops.PANELS:
        assert name in MESSAGE_EN, name


def test_etykiety_transportu_dns_maja_tlumaczenie():
    zrodla = {
        "plain": "Zwykły DNS (UDP/TCP 53)",
        "doh": "DNS-over-HTTPS (szyfrowany)",
        "dot": "DNS-over-TLS (szyfrowany)",
    }
    for enc in dns.Encryption:
        assert zrodla[enc.value] in MESSAGE_EN, enc.value


def test_wszystkie_msgid_z_kodu_maja_tlumaczenie():
    """Test pilnuje, zeby nowe komunikaty nie wchodzily bez tlumaczenia.

    Skanuje drzewo skladni calych zrodel pod katem wywolania ``i18n.t("...")``
    i wymaga obecnosci kazdego stalowego msgid w ``MESSAGE_EN``.
    """

    braki: list[str] = []
    for sciezka in sorted((KORZEN / "sentinel").rglob("*.py")):
        drzewo = ast.parse(sciezka.read_text(encoding="utf-8"), filename=str(sciezka))
        for wezel in ast.walk(drzewo):
            if not isinstance(wezel, ast.Call):
                continue
            funkcja = wezel.func
            nazwa = getattr(funkcja, "attr", None) or getattr(funkcja, "id", None)
            if nazwa != "t" or not wezel.args:
                continue
            pierwszy = wezel.args[0]
            tekst = _stala(pierwszy)
            if tekst is not None and tekst not in MESSAGE_EN:
                braki.append(f"{sciezka.name}:{wezel.lineno} {tekst[:56]!r}")
    assert not braki, "brak tlumaczen EN dla: " + "; ".join(braki[:8])


def _stala(wezel) -> str | None:
    """Zwraca tekst stalowej (lacznie z niejawna konkatenacja stringow)."""

    if isinstance(wezel, ast.Constant) and isinstance(wezel.value, str):
        return wezel.value
    if isinstance(wezel, ast.BinOp) and isinstance(wezel.op, ast.Add):
        lewo = _stala(wezel.left)
        prawo = _stala(wezel.right)
        if lewo is not None and prawo is not None:
            return lewo + prawo
    return None


# --------------------------------------------------------------------------- #
# Odmiana liczebnikowa
# --------------------------------------------------------------------------- #


def test_plural_polski(jezyk):
    jezyk.set_lang(jezyk.PL)
    formy = {"one": "1 opcja", "few": "kilka opcji", "many": "duzo opcji"}
    assert jezyk.plural(1, formy) == "1 opcja"
    assert jezyk.plural(2, formy) == "kilka opcji"
    assert jezyk.plural(4, formy) == "kilka opcji"
    assert jezyk.plural(5, formy) == "duzo opcji"
    assert jezyk.plural(22, formy) == "kilka opcji"
    assert jezyk.plural(12, formy) == "duzo opcji"
    assert jezyk.plural(14, formy) == "duzo opcji"


def test_plural_angielski(jezyk):
    jezyk.set_lang(jezyk.EN)
    formy = {"one": "one", "many": "many"}
    assert jezyk.plural(1, formy) == "one"
    assert jezyk.plural(0, formy) == "many"
    assert jezyk.plural(2, formy) == "many"
    assert jezyk.plural(5, formy) == "many"


def test_czas_pracy_jest_tlumaczony(jezyk):
    """REGRESJA: sztywne ``f"{days} dni"`` brzmialo blednie dla 1 i 2, a przy
    jezyku angielskim pokazywalo polskie slowa."""

    from sentinel.core.report import SystemReport

    jezyk.set_lang(jezyk.PL)
    assert SystemReport(uptime_minutes=1440).uptime_text() == "1 dzień 0 minut"
    assert SystemReport(uptime_minutes=2880).uptime_text() == "2 dni 0 minut"

    jezyk.set_lang(jezyk.EN)
    assert SystemReport(uptime_minutes=1440).uptime_text() == "1 day 0 minutes"
    assert SystemReport(uptime_minutes=2880).uptime_text() == "2 days 0 minutes"


# --------------------------------------------------------------------------- #
# Katalog: wlasciwosci zlokalizowane
# --------------------------------------------------------------------------- #


def test_loc_title_zwraca_tytul_w_aktywnym_jezyku(jezyk):
    option = catalog.get_option("dns_adguard_doh")
    jezyk.set_lang(jezyk.PL)
    assert option.loc_title == option.title == "AdGuard DNS przez DNS-over-HTTPS"
    jezyk.set_lang(jezyk.EN)
    assert option.loc_title == "AdGuard DNS over DNS-over-HTTPS"
    assert option.title == "AdGuard DNS przez DNS-over-HTTPS", "pole zrodlowe nie moze sie zmienic"


def test_loc_group_i_loc_description(jezyk):
    option = catalog.get_option("disable_telemetry")
    jezyk.set_lang(jezyk.EN)
    assert option.loc_group == "Telemetry and diagnostics"
    assert option.loc_description != option.description
    assert option.loc_description.startswith("Sets the diagnostic data level")


def test_loc_risk_note_pusty_gdy_brak_ryzyka(jezyk):
    jezyk.set_lang(jezyk.EN)
    bezpieczna = next(o for o in catalog.ALL_OPTIONS if not o.risky)
    assert bezpieczna.loc_risk_note == ""


def test_loc_risk_note_tlumaczony(jezyk):
    jezyk.set_lang(jezyk.EN)
    ryzykowna = catalog.get_option("opt_mitigations_off")
    assert "Lowers security" in ryzykowna.loc_risk_note


def test_kategorie_maja_zlokalizowane_tytuly(jezyk):
    jezyk.set_lang(jezyk.EN)
    tytuly = [c.loc_title for c in catalog.CATEGORIES]
    assert "Overview" in tytuly
    assert "Security" in tytuly
    assert "Pulpit" not in tytuly


def test_wyszukiwarka_dziala_niezaleznie_od_jezyka(jezyk):
    """Wyszukiwanie po slowach kluczowych i identyfikatorze musi dzialac przy EN."""

    jezyk.set_lang(jezyk.EN)
    assert catalog.search("adguard")
    assert catalog.search("asr")


# --------------------------------------------------------------------------- #
# Etykiety stanow
# --------------------------------------------------------------------------- #


def test_etykiety_stanow_po_angielsku(jezyk):
    from sentinel.ui import theme

    jezyk.set_lang(jezyk.EN)
    assert theme.state_label("on") == "ENABLED"
    assert theme.state_label("off") == "DISABLED"
    assert theme.state_label("unknown") == "UNKNOWN"
    assert theme.severity_label("warn") == "WARNING"
    assert theme.severity_label("bad") == "PROBLEM"


def test_etykiety_stanow_po_polsku(jezyk):
    from sentinel.ui import theme

    jezyk.set_lang(jezyk.PL)
    assert theme.state_label("on") == "WŁĄCZONE"
    assert theme.severity_label("warn") == "UWAGA"


def test_kluczowe_slowa_maja_tlumaczenie(jezyk):
    """Terminy uzywane w wielu miejscach - upewniamy sie, ze sa w tabeli.

    Bez tego np. naglowek grupy moglby zostac po polsku przy jezyku EN, bo
    ``GROUP_EN`` i ``MESSAGE_EN`` sa przeszukiwane osobno.
    """

    jezyk.set_lang(jezyk.EN)
    # Porownanie wyniku z tekstem zrodlowym nie wystarczy: nazwy wlasne
    # ("Windows Update", "Microsoft Defender") sa poprawnie identyczne w obu
    # jezykach. Sprawdzamy wiec obecnosc klucza w tabeli, a dla terminow
    # tlumaczalnych dodatkowo zmiane tekstu.
    for termin in ("Usługi", "Windows Update", "Włącz", "Wyłącz", "Gotowe", "BŁĄD"):
        assert termin in MESSAGE_EN, f"{termin!r} nie ma wpisu w MESSAGE_EN"

    for termin, oczekiwane in (
        ("Usługi", "Services"),
        ("Włącz", "Enable"),
        ("Wyłącz", "Disable"),
        ("Gotowe", "Done"),
        ("BŁĄD", "ERROR"),
    ):
        assert jezyk.t(termin) == oczekiwane, termin


def test_nazwy_grup_katalogu_maja_tlumaczenie_w_message_en():
    """``i18n.tr_group()`` szuka w ``GROUP_EN``, ale ``i18n.t()`` (uzywane np.
    przez panele systemowe) szuka w ``MESSAGE_EN``. Nazwy grup pokrywajace sie
    z innymi napisami musza byc obecne w obu tabelach, inaczej czesc UI zostaje
    po polsku.
    """

    nakladajace = []
    for option in catalog.ALL_OPTIONS:
        grupa = option.group
        if grupa in MESSAGE_EN and GROUP_EN.get(grupa) != MESSAGE_EN[grupa]:
            nakladajace.append((grupa, GROUP_EN.get(grupa), MESSAGE_EN[grupa]))
    assert not nakladajace, nakladajace


# --------------------------------------------------------------------------- #
# Tabele nie moga sie rozjechac
# --------------------------------------------------------------------------- #


def test_tabele_nie_maja_sprzecznych_duplikatow():
    """``tables.py`` scala ``messages_en`` i podnosi blad przy konflikcie."""

    from sentinel.i18n import messages_en

    for klucz, wartosc in messages_en.MESSAGES_EN.items():
        if klucz in MESSAGE_EN:
            assert MESSAGE_EN[klucz] == wartosc, f"konflikt dla {klucz!r}"


def test_zadne_tlumaczenie_nie_jest_puste():
    puste = [k for k, v in MESSAGE_EN.items() if not v or not v.strip()]
    assert not puste, puste[:6]


def test_tabele_nie_maja_emoji():
    """Uzytkownik prosil o usuniecie emoji z UI - dotyczy to tez tlumaczen."""

    trafione = [k for k in MESSAGE_EN if EMOJI.search(k)]
    trafione += [v for v in MESSAGE_EN.values() if EMOJI.search(v)]
    for wpis in CATALOG_EN.values():
        for wartosc in wpis.values():
            if EMOJI.search(wartosc):
                trafione.append(wartosc)
    assert not trafione, trafione[:6]


def test_tlumaczenia_katalogu_nie_sa_kopia_polskiego():
    """Tytul po angielsku nie moze byc identyczny z polskim - to oznaczaloby
    brak tlumaczenia.

    Wyjatki to nazwy wlasne produktow, ktore w dokumentacji dostawcy wystepuja
    w tej samej postaci po polsku i angielsku (``Google Public DNS`` oraz
    ``AdGuard DNS — Family Protection`` - tak AdGuard nazywa ten wariant
    resolvera w swojej dokumentacji).
    """

    dozwolone = {"Google Public DNS", "AdGuard DNS — Family Protection"}
    kopie = [
        option.id
        for option in catalog.ALL_OPTIONS
        if (CATALOG_EN.get(option.id) or {}).get("title") == option.title
        and option.title not in dozwolone
    ]
    assert not kopie, kopie
