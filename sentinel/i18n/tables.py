r"""Tabele tlumaczen angielskich.

Kluczem jest **tekst zrodlowy (polski)** dla komunikatow interfejsu oraz
**identyfikator opcji** dla katalogu - dzieki temu zmiana tresci po polsku nie
zrywa powiazania tlumaczenia.

Brak wpisu oznacza wyswietlenie tekstu polskiego, nigdy pustego napisu.
"""

from __future__ import annotations

# --------------------------------------------------------------------------- #
# Zakladki (kategorie)
# --------------------------------------------------------------------------- #

CATEGORY_EN: dict[tuple[str, str], str] = {
    # Zakladka priorytetowa - konfigurator instalatora playbooka.
    ("installer", "title"): "Project Sentinel",
    ("installer", "subtitle"): "Installer configurator: choose playbook options and export a ready catalog",
    ("dashboard", "title"): "Overview",
    ("dashboard", "subtitle"): "System state, presets and bulk operations",
    ("privacy", "title"): "Privacy",
    ("privacy", "subtitle"): "Telemetry, advertising ID, activity history",
    ("security", "title"): "Security",
    ("security", "subtitle"): "Defender, ASR rules, remote services, authentication",
    ("network", "title"): "Network and DNS",
    ("network", "subtitle"): "Encrypted DNS, firewall, sharing, TCP tuning",
    ("performance", "title"): "Performance",
    ("performance", "subtitle"): "Power, GPU, disk, services that load the system",
    ("gaming", "title"): "Gaming",
    ("gaming", "subtitle"): "Game Mode, Game DVR, CPU and GPU priorities",
    ("interface", "title"): "Appearance and Explorer",
    ("interface", "subtitle"): "Taskbar, Start menu, File Explorer",
    ("apps", "title"): "Apps and services",
    ("apps", "subtitle"): "Unneeded apps, notifications, automatic updates",
    ("diagnostics", "title"): "Diagnostics",
    ("diagnostics", "subtitle"): "System state report and operation log",
}

# --------------------------------------------------------------------------- #
# Grupy opcji
# --------------------------------------------------------------------------- #

GROUP_EN: dict[str, str] = {
    "Alternatywne resolvery": "Alternative resolvers",
    "Aplikacje systemowe": "System apps",
    "Dostęp zdalny": "Remote access",
    "Dysk i system plików": "Disk and file system",
    "Eksplorator i pliki": "Explorer and files",
    "Eksplorator plików": "File Explorer",
    "GPU": "GPU",
    "Grafika w grach": "Game graphics",
    "Konserwacja": "Maintenance",
    "Konto i ekran": "Account and screen",
    "Kontrola konta użytkownika": "User Account Control",
    "Microsoft Defender": "Microsoft Defender",
    "Okna": "Windows",
    "Optymalizacja TCP": "TCP tuning",
    "Pasek zadań": "Taskbar",
    "Powiadomienia": "Notifications",
    "Procesor": "Processor",
    "Reguły ASR — Aplikacje firm trzecich": "ASR rules — third-party apps",
    "Reguły ASR — Kontrola uruchamiania": "ASR rules — execution control",
    "Reguły ASR — Ochrona przed ransomware": "ASR rules — ransomware protection",
    "Reguły ASR — Poczta i pliki": "ASR rules — mail and files",
    "Reguły ASR — Poświadczenia i procesy": "ASR rules — credentials and processes",
    "Reguły ASR — Skrypty": "ASR rules — scripts",
    "Reguły ASR — Trwałość i urządzenia": "ASR rules — persistence and devices",
    "Reklamy i personalizacja": "Ads and personalization",
    "Start systemu": "System startup",
    "Szyfrowany DNS": "Encrypted DNS",
    "Telemetria i diagnostyka": "Telemetry and diagnostics",
    "Telemetria sieciowa": "Network telemetry",
    "Tryb gry i pasek gry": "Game Mode and Game Bar",
    "Usługi": "Services",
    "Usługi gier": "Gaming services",
    "Usługi sieciowe": "Network services",
    "Usługi w tle": "Background services",
    "Uwierzytelnianie": "Authentication",
    "Widoczność w sieci": "Network visibility",
    "Windows Update": "Windows Update",
    "Wyszukiwanie i asystent": "Search and assistant",
    "Zadania zaplanowane": "Scheduled tasks",
    "Zapora sieciowa": "Firewall",
    "Zasilanie": "Power",
}

# --------------------------------------------------------------------------- #
# Katalog opcji: identyfikator -> {title, desc, risk}
# --------------------------------------------------------------------------- #

# Tlumaczenia katalogu mieszkaja w osobnym module (109 opcji x tytul/opis/ryzyko).
from .catalog_en import CATALOG_EN  # noqa: E402  (import celowo po stalych)

# --------------------------------------------------------------------------- #
# Komunikaty interfejsu, dziennika i warstwy core
# --------------------------------------------------------------------------- #

MESSAGE_EN: dict[str, str] = {
    # --- przyciski i etykiety ---
    "Włącz": "Enable",
    "Wyłącz": "Disable",
    "Przywróć stan poprzedni": "Restore previous state",
    "Wyczyść": "Clear",
    "Zastosuj DNS": "Apply DNS",
    "Testuj resolver": "Test resolver",
    "Przywróć DNS z DHCP": "Restore DNS from DHCP",
    "Zbierz pełny raport": "Collect full report",
    "Przełącz wszystkie reguły ASR w tryb audytu": "Switch all ASR rules to audit mode",
    "Zapisz raport do pliku": "Save report to file",
    "Wyczyść pliki tymczasowe teraz": "Clean temporary files now",
    "Wyczyść pamięć podręczną DNS": "Clear DNS cache now",
    "Odśwież stan": "Refresh state",
    "Zastosuj zalecany zestaw": "Apply recommended set",
    "Zastosuj wszystko ({count})": "Apply everything ({count})",
    "Wybierz opcję z listy": "Select an option from the list",
    "Filtruj opcje po nazwie, opisie lub identyfikatorze…": "Filter options by name, description or ID…",
    "Pokaż ryzykowne": "Show risky options",
    "Dziennik operacji": "Operation log",
    "Wskaźniki": "Metrics",
    "Wskazniki": "Metrics",
    "Operacje zbiorcze": "Bulk operations",
    "Panele systemowe": "System panels",
    "Konserwacja": "Maintenance",
    "Resolver": "Resolver",
    "Transport": "Transport",
    "Stan systemu": "System state",
    "Zapisz raport": "Save report",
    "Plik tekstowy (*.txt)": "Text file (*.txt)",
    "Uruchom ponownie jako administrator": "Restart as administrator",
    "Zamknij": "Close",
    "Szyfrowany DNS": "Encrypted DNS",

    # --- stany ---
    "WŁĄCZONE": "ENABLED",
    "WYŁĄCZONE": "DISABLED",
    "NIEZNANE": "UNKNOWN",
    "OK": "OK",
    "INFO": "INFO",
    "UWAGA": "WARNING",
    "PROBLEM": "PROBLEM",
    "RYZYKO": "RISKY",
    "RESTART": "RESTART",
    "STAN: {state}": "STATE: {state}",

    # --- dziennik ---
    "Odczyt stanu systemu…": "Reading system state…",
    "Przywracanie stanu poprzedniego: {title}": "Restoring previous state: {title}",
    "Włączanie: {title}": "Enabling: {title}",
    "Wyłączanie: {title}": "Disabling: {title}",
    "Odczyt stanów nie powiódł się: {message}": "Failed to read states: {message}",
    "Część zmian wymaga ponownego uruchomienia komputera.": "Some changes require a computer restart.",
    "Ta operacja wymaga uprawnień administratora.": "This operation requires administrator privileges.",
    "Zmiana DNS wymaga uprawnień administratora.": "Changing DNS requires administrator privileges.",
    "Zadanie przy starcie wymaga uprawnień administratora.": "The startup task requires administrator privileges.",
    "Tryb audytu ASR wymaga uprawnień administratora.": "ASR audit mode requires administrator privileges.",
    "Anulowano operację zbiorczą.": "Bulk operation cancelled.",
    "Bieżąca strona nie zawiera listy opcji.": "The current page does not contain an option list.",
    "Brak opcji do zastosowania na tej stronie.": "No options to apply on this page.",
    "Brak opcji w wybranym zestawie.": "The selected set contains no options.",
    "Aplikacja jest już uruchomiona.": "The application is already running.",

    # --- uprawnienia ---
    "Wymagane uprawnienia administratora": "Administrator privileges required",
    "Nie udało się uruchomić ponownie: {message}": "Failed to restart: {message}",
    "uruchomiono kopię z podwyższonymi uprawnieniami": "started a copy with elevated privileges",
    "już działa jako administrator": "already running as administrator",

    # --- inspektor ---
    "Każda opcja pokazuje rzeczywisty stan odczytany z systemu. "
    "Przed zmianą zapisywana jest kopia dotychczasowych wartości, "
    "którą można przywrócić jednym kliknięciem.":
        "Every option shows the actual state read from the system. "
        "Before a change, the current values are backed up and can be restored "
        "with a single click.",
    "Odtwarza wartości zapisane przed ostatnią zmianą tej opcji":
        "Restores the values saved before the last change to this option",

    # --- Pulpit ---
    "Ocena bezpieczeństwa": "Security score",
    "Włączone opcje": "Enabled options",
    "Znalezione problemy": "Issues found",
    "Dostępnych opcji": "Options available",
    "Utwórz punkt przywracania systemu przed zmianami": "Create a system restore point before changes",
    "Pytaj o potwierdzenie przed operacjami zbiorczymi": "Ask for confirmation before bulk operations",
    "Czyść pliki tymczasowe i pamięć DNS przy każdym starcie systemu":
        "Clean temporary files and the DNS cache at every system start",
    "Otwarto panel: {name}": "Opened panel: {name}",
    "Nie udało się otworzyć {name}: {message}": "Failed to open {name}: {message}",
    "Zadanie konserwacji: {detail}": "Maintenance task: {detail}",
    "Czyszczenie plików tymczasowych…": "Cleaning temporary files…",
    "Zastosować zalecany zestaw ustawień?": "Apply the recommended set of settings?",
    "Stosowanie zalecanego zestawu…": "Applying the recommended set…",
    "Stosowanie zalecanego zestawu ({count} opcji)…": "Applying the recommended set ({count} options)…",
    "Punkt przywracania: {detail}": "Restore point: {detail}",
    "Punkt przywracania systemu": "System restore point",
    "VLMN Sentinel — przed zmianami zbiorczymi": "VLMN Sentinel — before bulk changes",
    "{label}: {detail}": "{label}: {detail}",
    "Zakończono: {ok} pomyślnie": "Finished: {ok} succeeded",
    "{title}: {detail}": "{title}: {detail}",

    # --- panel DNS ---
    "Karty docelowe: —": "Target adapters: —",
    "Karty docelowe: odczyt…": "Target adapters: reading…",
    "Karty docelowe: {targets}": "Target adapters: {targets}",
    "Pominięte: {skipped}": "Skipped: {skipped}",
    "Stosowanie DNS: {name} ({enc})": "Applying DNS: {name} ({enc})",
    "Testowanie resolvera {server}…": "Testing resolver {server}…",
    "Przywracanie automatycznego DNS (DHCP)…": "Restoring automatic DNS (DHCP)…",
    "Zwykły DNS (UDP/TCP 53)": "Plain DNS (UDP/TCP 53)",
    "DNS-over-HTTPS (szyfrowany)": "DNS-over-HTTPS (encrypted)",
    "DNS-over-TLS (szyfrowany)": "DNS-over-TLS (encrypted)",
    "Ustaw także adresy IPv6": "Also set IPv6 addresses",
    "Testuj serwer przed i po zmianie": "Test the server before and after the change",
    "{provider}: brak adresu do przetestowania.": "{provider}: no address available for testing.",
    "karty sieciowe": "network adapters",
    "inwentaryzacja sieci": "network inventory",
    "DNS automatyczny": "Automatic DNS",
    "test {server}": "test {server}",

    # --- Diagnostyka ---
    "Kliknij „Zbierz pełny raport”, aby przeanalizować stan systemu.":
        "Click “Collect full report” to analyse the system state.",
    "Zbieranie raportu… interfejs pozostaje aktywny.": "Collecting report… the interface stays responsive.",
    "Zbieranie raportu diagnostycznego…": "Collecting diagnostics report…",
    "Raport gotowy": "Report ready",
    "Błąd raportu": "Report error",
    "Raport diagnostyczny: ocena {score}/100": "Diagnostics report: score {score}/100",
    "Raport diagnostyczny nie powiódł się: {message}": "Diagnostics report failed: {message}",
    "Raport zapisany: {path}": "Report saved: {path}",
    "Nie udało się zapisać raportu: {exc}": "Failed to save the report: {exc}",
    "Przełączanie wszystkich reguł ASR w tryb audytu…": "Switching all ASR rules to audit mode…",
    "Nie udało się zebrać raportu:\n\n{message}": "Failed to collect the report:\n\n{message}",
    "Raport zebrany w {seconds:.1f} s. Ocena: {score}/100, problemy: {problems}.":
        "Report collected in {seconds:.1f} s. Score: {score}/100, issues: {problems}.",
    "tryb audytu ASR": "ASR audit mode",

    # --- liczniki i odmiana liczebnikowa ---
    "{visible} z {total} opcji": "{visible} of {total} options",
    "{n} dzień": "{n} day",
    "{n} dni": "{n} days",
    "{n} godzina": "{n} hour",
    "{n} godziny": "{n} hours",
    "{n} godzin": "{n} hours",
    "{n} minuta": "{n} minute",
    "{n} minuty": "{n} minutes",
    "{n} minut": "{n} minutes",
}


# --------------------------------------------------------------------------- #
# Komunikaty warstwy core i pozostale teksty interfejsu
# --------------------------------------------------------------------------- #
#
# Wydzielone do osobnego modulu ze wzgledu na rozmiar (ponad 250 wpisow).
# Scalane tutaj, zeby ``i18n.t()`` mialo jedna tabele do przeszukania.

from .messages_en import MESSAGES_EN as _MESSAGES_EN  # noqa: E402

_duplikaty = [k for k in _MESSAGES_EN if k in MESSAGE_EN and MESSAGE_EN[k] != _MESSAGES_EN[k]]
if _duplikaty:
    # Rozbiezne duplikaty oznaczalyby, ze jedno z tlumaczen jest przestarzale.
    raise ImportError(f"konflikt tlumaczen w tabelach: {_duplikaty[:5]}")

MESSAGE_EN.update(_MESSAGES_EN)
