r"""Angielskie tlumaczenia komunikatow warstwy core i interfejsu.

Podzial na osobny modul wynika z rozmiaru: ponad 250 wpisow. Tabela
:data:`MESSAGE_EN` z ``tables.py`` jest scalana z ta (patrz ``tables.py``).

Kluczem jest **dokladny tekst zrodlowy (polski)**, wartoscia - tlumaczenie.
Znaczniki ``{nazwa}`` musza wystepowac w obu wersjach identycznie, bo sa
podstawiane przez ``str.format``.
"""

from __future__ import annotations

MESSAGES_EN: dict[str, str] = {
    # ------------------------------------------------------------------ #
    # Raport diagnostyczny - naglowki i etykiety
    # ------------------------------------------------------------------ #
    "RAPORT STANU SYSTEMU — VLMN Project Sentinel": "SYSTEM STATE REPORT — VLMN Project Sentinel",
    "System": "System",
    "Administrator": "Administrator",
    "Czas pracy": "Uptime",
    "Pamięć": "Memory",
    "Procesy / usługi": "Processes / services",
    "Ocena ogólna": "Overall score",
    "DYSKI": "DISKS",
    "SIEĆ I DNS": "NETWORK AND DNS",
    "ZAPORA": "FIREWALL",
    "Defender": "Defender",
    "Zapora": "Firewall",
    "Sieć": "Network",
    "Dysk": "Disk",
    "Start systemu": "System startup",
    "Przywracanie": "Restore",
    "USTALENIA ({count})": "FINDINGS ({count})",
    "Czas zbierania: {seconds:.1f} s": "Collection time: {seconds:.1f} s",
    "tak": "yes",
    "NIE": "NO",
    "włączona": "enabled",
    "WYŁĄCZONA": "DISABLED",
    "włączony": "enabled",
    "WYŁĄCZONY": "DISABLED",
    "({days} dni)": "({days} days)",
    "  {drive:4} {free_gb:7.1f} GB wolnego z {size_gb:7.1f} GB ({free_percent:.0f}%)":
        "  {drive:4} {free_gb:7.1f} GB free of {size_gb:7.1f} GB ({free_percent:.0f}%)",
    "  niedostępny: {error}": "  unavailable: {error}",
    "ochrona w czasie rzeczywistym": "real-time protection",
    "blokowanie PUA": "PUA blocking",
    "ochrona chmurowa": "cloud protection",
    "ochrona przed modyfikacją": "tamper protection",
    "definicje": "definitions",
    "reguły ASR (blokowanie)": "ASR rules (blocking)",
    "{block} z {total}": "{block} of {total}",
    "  resolver: {provider}": "  resolver: {provider}",
    "  DoH w kliencie DNS: {state}": "  DoH in the DNS client: {state}",
    "  karty internetowe: {cards}": "  internet-facing adapters: {cards}",
    "{processes} / {services} działających": "{processes} / {services} running",
    "{percent:.0f}% z {total:.1f} GB": "{percent:.0f}% of {total:.1f} GB",

    # ------------------------------------------------------------------ #
    # Raport diagnostyczny - ustalenia
    # ------------------------------------------------------------------ #
    "Brak uprawnień administratora": "No administrator privileges",
    "Większość zmian wymaga podwyższonych uprawnień. Uruchom aplikację ponownie jako administrator.":
        "Most changes require elevated privileges. Restart the application as an administrator.",
    "System działa ponad 10 dni bez restartu": "The system has been running for over 10 days without a restart",
    "Czas pracy: {uptime}. Długi czas działania utrwala wycieki pamięci i uniemożliwia zastosowanie części zmian. Zalecany pełny restart.":
        "Uptime: {uptime}. Long uptime entrenches memory leaks and prevents some changes from being applied. A full restart is recommended.",
    "Bardzo wysokie użycie pamięci RAM": "Very high RAM usage",
    "{percent:.0f}% z {total:.1f} GB. System zacznie intensywnie stronicować na dysk.":
        "{percent:.0f}% of {total:.1f} GB. The system will start paging heavily to disk.",
    "Mało miejsca na dysku {drive}": "Low free space on drive {drive}",
    "Wolne: {free_gb:.1f} GB ({free_percent:.0f}%). Poniżej 10% Windows zwalnia, a aktualizacje mogą się nie zainstalować.":
        "Free: {free_gb:.1f} GB ({free_percent:.0f}%). Below 10% Windows slows down and updates may fail to install.",
    "Nie udało się odczytać stanu Microsoft Defender": "Failed to read the Microsoft Defender state",
    "Ochrona w czasie rzeczywistym jest wyłączona": "Real-time protection is disabled",
    "To podstawowa warstwa antywirusowa. Włącz ją w zakładce Bezpieczeństwo.":
        "This is the core antivirus layer. Enable it in the Security tab.",
    "Blokowanie PUA nie jest aktywne": "PUA blocking is not active",
    "Potencjalnie niechciane aplikacje (adware, instalatory z dodatkami) nie są blokowane.":
        "Potentially unwanted applications (adware, bundled installers) are not blocked.",
    "Definicje zagrożeń są nieaktualne": "Threat definitions are out of date",
    "Ostatnia aktualizacja: {age} dni temu. Zalecane poniżej 7 dni.":
        "Last update: {age} days ago. Fewer than 7 days is recommended.",
    "Włączona tylko część reguł ASR": "Only some ASR rules are enabled",
    "Aktywne w trybie blokowania: {block} z {total}. Reguły ASR blokują najczęstsze techniki początkowe ataków.":
        "Active in blocking mode: {block} of {total}. ASR rules block the most common initial attack techniques.",
    "Duża liczba wykluczeń skanowania": "A large number of scan exclusions",
    "Zdefiniowano {count} wykluczeń. Wykluczone ścieżki nie są skanowane — sprawdź, czy nie zostały dodane przez malware.":
        "{count} exclusions are defined. Excluded paths are not scanned — check whether they were added by malware.",
    "Ustawiono niestandardowy serwer DNS": "A custom DNS server is configured",
    "Aktywny resolver: {provider}.": "Active resolver: {provider}.",
    "Obsługa DoH jest włączona w kliencie DNS.": "DoH support is enabled in the DNS client.",
    "Zapytania mogą iść nieszyfrowanym UDP — włącz wariant DNS-over-HTTPS w zakładce Sieć i DNS.":
        "Queries may go over unencrypted UDP — enable the DNS-over-HTTPS variant in the Network and DNS tab.",
    "DNS pochodzi z routera lub od operatora": "DNS comes from the router or the ISP",
    "Zapytania DNS nie są filtrowane ani szyfrowane. Rozważ AdGuard DNS przez DoH w zakładce Sieć i DNS.":
        "DNS queries are neither filtered nor encrypted. Consider AdGuard DNS over DoH in the Network and DNS tab.",
    "Wykryto {count} wirtualnych kart sieciowych": "Detected {count} virtual network adapters",
    "Zmiany DNS są stosowane wyłącznie na kartach fizycznych z bramą domyślną — to właśnie chroni przed utratą internetu przy wirtualizacji (Hyper-V, WSL).":
        "DNS changes are applied only to physical adapters with a default gateway — this is what prevents losing internet access when virtualisation (Hyper-V, WSL) is in use.",
    "Zapora Windows jest wyłączona dla niektórych profili": "Windows Firewall is disabled for some profiles",
    "Profile bez ochrony: {profiles}. Komputer jest widoczny i podatny w tych sieciach.":
        "Unprotected profiles: {profiles}. The computer is visible and exposed on those networks.",
    "Zapora Windows działa dla wszystkich profili": "Windows Firewall is active for all profiles",
    "Aktywne reguły: {total}. Reguły wykrywania sieci włączone: {discovery}.":
        "Active rules: {total}. Network discovery rules enabled: {discovery}.",
    "Reguły Zdalnego pulpitu są włączone": "Remote Desktop rules are enabled",
    "Port 3389 jest dostępny w zaporze. Wyłącz Zdalny pulpit w zakładce Bezpieczeństwo, jeśli nie używasz połączeń zdalnych.":
        "Port 3389 is open in the firewall. Disable Remote Desktop in the Security tab if you do not use remote connections.",
    "Udostępnianie plików jest dozwolone": "File sharing is allowed",
    "Włączone reguły udostępniania: {count}. W sieciach publicznych warto je wyłączyć.":
        "Sharing rules enabled: {count}. It is worth disabling them on public networks.",
    "Brak punktów przywracania systemu": "No system restore points",
    "Przed zbiorczymi zmianami warto utworzyć punkt przywracania — to najprostsza droga wycofania wszystkich modyfikacji naraz.":
        "It is worth creating a restore point before bulk changes — it is the simplest way to roll back all modifications at once.",
    "Duża liczba programów w autostarcie ({count})": "A large number of startup programs ({count})",
    "Każdy z nich wydłuża logowanie i zajmuje pamięć. Rozważ wyłączenie zbędnych pozycji w Menedżerze zadań.":
        "Each one lengthens sign-in and consumes memory. Consider disabling unnecessary entries in Task Manager.",
    "Nie wykryto problemów": "No problems detected",
    "Wszystkie sprawdzone wskaźniki są w normie.": "All checked indicators are within normal range.",
}
# --------------------------------------------------------------------------- #
# DNS i siec
# --------------------------------------------------------------------------- #

MESSAGES_EN.update({
    # --- nazwy i opisy providerow (kluczowane tekstem, bo UI robi t(provider.name))
    "AdGuard DNS — Standard": "AdGuard DNS — Standard",
    "AdGuard DNS — Family Protection": "AdGuard DNS — Family Protection",
    "AdGuard DNS — Non-filtering": "AdGuard DNS — Non-filtering",
    "Cloudflare — 1.1.1.1": "Cloudflare — 1.1.1.1",
    "Cloudflare — blokada malware": "Cloudflare — malware blocking",
    "Cloudflare — malware + treści dorosłe": "Cloudflare — malware + adult content",
    "Quad9 — blokada zagrożeń": "Quad9 — threat blocking",
    "Google Public DNS": "Google Public DNS",
    "Blokuje reklamy, trackery, phishing i domeny malware. Bezpieczny domyślny wybór dla większości użytkowników.":
        "Blocks ads, trackers, phishing and malware domains. A safe default choice for most users.",
    "Wszystko co Standard, dodatkowo blokuje treści dla dorosłych i wymusza Safe Search w wyszukiwarkach.":
        "Everything from Standard, plus blocking of adult content and enforced Safe Search in search engines.",
    "Szyfrowany resolver AdGuard bez żadnego filtrowania treści.":
        "An encrypted AdGuard resolver without any content filtering.",
    "Najszybszy publiczny resolver, brak filtrowania, polityka nieprowadzenia logów.":
        "The fastest public resolver, no filtering, no-logging policy.",
    "Filtruje domeny znane ze złośliwym oprogramowaniem, bez blokady reklam.":
        "Filters domains known to host malware, without blocking ads.",
    "Filtr złośliwych domen i treści dla dorosłych.": "Filters malicious domains and adult content.",
    "Filtruje phishing i malware na bazie list zagrożeń, bez blokady reklam.":
        "Filters phishing and malware based on threat lists, without blocking ads.",
    "Bardzo szybki i niezawodny, bez filtrowania treści.": "Very fast and reliable, without content filtering.",

    # --- transport
    "Zwykły DNS (UDP/TCP 53)": "Plain DNS (UDP/TCP 53)",
    "DNS-over-HTTPS (szyfrowany)": "DNS-over-HTTPS (encrypted)",
    "DNS-over-TLS (szyfrowany)": "DNS-over-TLS (encrypted)",

    # --- komunikaty dns.py
    "Automatyczny (DHCP / router)": "Automatic (DHCP / router)",
    "Serwer {server} nie odpowiada ({detail}). Zmiana nie została zastosowana — konfiguracja pozostała bez zmian.":
        "Server {server} does not respond ({detail}). The change was not applied — the configuration is unchanged.",
    "Serwer {server} odpowiada ({detail}).": "Server {server} responds ({detail}).",
    "Karty objęte zmianą: {aliases}": "Adapters affected by the change: {aliases}",
    "Wybrany provider nie ma adresów IP.": "The selected provider has no IP addresses.",
    "{provider} nie udostępnia DoH — użyto zwykłego DNS.": "{provider} does not offer DoH — plain DNS was used.",
    "{provider} nie udostępnia DoT — użyto zwykłego DNS.": "{provider} does not offer DoT — plain DNS was used.",
    "Nie udało się włączyć obsługi szyfrowanego DNS: {message}":
        "Failed to enable encrypted DNS support: {message}",
    "Zarejestrowano szablon {enc} dla {provider}.": "Registered the {enc} template for {provider}.",
    "Rejestracja szablonu szyfrowania zwróciła błąd: {message}":
        "Registering the encryption template returned an error: {message}",
    "Ustawienie DNS nie powiodło się: {message}": "Setting DNS failed: {message}",
    "Przywrócono poprzednią konfigurację DNS.": "Restored the previous DNS configuration.",
    "Przywrócono poprzednią konfigurację DNS — połączenie powinno działać.":
        "Restored the previous DNS configuration — the connection should work now.",
    "Uwaga: przywracanie z migawki zwróciło błąd: {message}":
        "Warning: restoring from the snapshot returned an error: {message}",
    "Weryfikacja po zmianie: OK ({detail}).": "Verification after the change: OK ({detail}).",
    "Weryfikacja po zmianie nie powiodła się ({detail}) — wycofuję zmiany.":
        "Verification after the change failed ({detail}) — rolling back the changes.",
    "Nie udało się odczytać kart sieciowych: {message}": "Failed to read network adapters: {message}",
    "Brak aktywnej karty sieciowej z bramą domyślną. Adaptery wirtualne (Hyper-V, WSL, Bluetooth) są celowo pomijane.":
        "No active network adapter with a default gateway. Virtual adapters (Hyper-V, WSL, Bluetooth) are deliberately skipped.",
    "Brak kart sieciowych do przywrócenia.": "No network adapters to restore.",
    "Przywracanie DHCP nie powiodło się: {message}": "Restoring DHCP failed: {message}",
    "Przywrócono automatyczne DNS (DHCP / router).": "Restored automatic DNS (DHCP / router).",
    "Uwaga: test rozwiązywania nazw po zmianie: {detail}":
        "Warning: name resolution test after the change: {detail}",

    # --- panel DNS w UI
    "Karty docelowe: —": "Target adapters: —",
    "Karty docelowe: odczyt…": "Target adapters: reading…",
    "Karty docelowe: {detail}": "Target adapters: {detail}",
    "Karty docelowe: {targets}": "Target adapters: {targets}",
    "Karty docelowe: brak aktywnej karty fizycznej z bramą domyślną":
        "Target adapters: no active physical adapter with a default gateway",
    "Pominięte: {skipped}": "Skipped: {skipped}",
    "brak": "none",
    "Stosowanie DNS: {name} ({enc})": "Applying DNS: {name} ({enc})",
    "Testowanie resolvera {server}…": "Testing resolver {server}…",
    "Przywracanie automatycznego DNS (DHCP)…": "Restoring automatic DNS (DHCP)…",
    "Zmiana jest stosowana wyłącznie na kartach fizycznych z bramą domyślną. Adaptery wirtualne (Hyper-V, WSL, Bluetooth) są pomijane, co zapobiega utracie łączności. Serwer jest testowany przed zapisem konfiguracji, a w razie braku odpowiedzi zmiany są wycofywane automatycznie.":
        "The change is applied only to physical adapters with a default gateway. Virtual adapters (Hyper-V, WSL, Bluetooth) are skipped, which prevents losing connectivity. The server is tested before the configuration is written, and if it does not respond the changes are rolled back automatically.",
    "Bez IPv6 system może preferować resolver z DHCP dla zapytań IPv6, co powodowałoby mieszanie ruchu między filtrowanym a niefiltrowanym DNS.":
        "Without IPv6 the system may prefer the DHCP resolver for IPv6 queries, which would mix traffic between filtered and unfiltered DNS.",
    "Sprawdza, czy resolver odpowiada z tej sieci. Jeśli nie odpowiada — zmiana nie jest stosowana, a po zmianie następuje automatyczny rollback.":
        "Checks whether the resolver responds from this network. If it does not, the change is not applied; after a change an automatic rollback follows.",
    "Sprawdza, czy wybrany serwer odpowiada z tej sieci": "Checks whether the selected server responds from this network",
    "Zdejmuje statyczne adresy i wraca do ustawień automatycznych": "Removes static addresses and returns to automatic settings",
    "{provider}: brak adresu do przetestowania.": "{provider}: no address available for testing.",
    "Ustaw także adresy IPv6": "Also set IPv6 addresses",
    "Testuj serwer przed i po zmianie": "Test the server before and after the change",
    "Resolver": "Resolver",
    "Transport": "Transport",
    "Szyfrowany DNS": "Encrypted DNS",
    "zastosowano": "applied",
    "brak szczegółów": "no details",
    "przywrócono DHCP": "restored DHCP",
    "DNS automatyczny": "Automatic DNS",
    "test {server}": "test {server}",
    "karty sieciowe": "network adapters",
    "inwentaryzacja sieci": "network inventory",
})

# --------------------------------------------------------------------------- #
# Komunikaty warstwy core, dziennika i pozostale teksty UI
# --------------------------------------------------------------------------- #

MESSAGES_EN.update({
    # --- dziennik i ogolne
    "Gotowe": "Done",
    "zastosowano": "applied",
    "nie powiodło się": "failed",
    "BŁĄD": "ERROR",
    "BŁĄD ": "ERROR",
    "[włącz]": "[enable]",
    "[wyłącz]": "[disable]",
    "[przywróć]": "[restore]",
    "przekroczono limit czasu": "timed out",
    "kod wyjścia {code}": "exit code {code}",
    "puste polecenie": "empty command",
    "pusta ścieżka": "empty path",
    "pominięto": "skipped",
    "brak odpowiedzi": "no response",
    "nie znaleziono programu: {name}": "program not found: {name}",
    "nie udało się odczytać odpowiedzi JSON": "failed to parse the JSON response",
    "wyjątek: {exc}": "exception: {exc}",
    "powłoka odrzuciła żądanie (kod {code})": "the shell rejected the request (code {code})",
    "ShellExecuteW zwróciło kod {code} (odrzucono UAC lub brak pliku)":
        "ShellExecuteW returned code {code} (UAC declined or the file is missing)",
    "już działa jako administrator": "already running as administrator",
    "uruchomiono kopię z podwyższonymi uprawnieniami": "started a copy with elevated privileges",
    "usługa zatrzymana": "service stopped",
    "brak uprawnień do zapisu": "no permission to write",
    "brak uprawnień do usunięcia wartości": "no permission to delete the value",
    "brak implementacji": "no implementation",
    "nieobsługiwana akcja: {name}": "unsupported action: {name}",
    "zapisano, ale odczyt zwraca {actual} (oczekiwano {expected}) — prawdopodobnie blokuje to zasada grupowa lub ochrona systemu":
        "written, but reading back returns {actual} (expected {expected}) — most likely blocked by a group policy or system protection",
    "nieznany klucz główny: {root}": "unknown root key: {root}",
    "brak zapisanej kopii stanu dla tej opcji": "no saved state backup for this option",
    "opcja nie modyfikowała rejestru — kopia nie zawiera wpisów":
        "the option did not modify the registry — the backup contains no entries",
    "przywrócono poprzedni stan ({applied} wartości rejestru)":
        "restored the previous state ({applied} registry values)",
    "przywrócono {applied} z {total}; problemy: {problems}":
        "restored {applied} of {total}; problems: {problems}",

    # --- silnik
    "brak akcji dla stanu {state} — ta opcja jest jednokierunkowa (np. operacja jednorazowa)":
        "no action for the {state} state — this option is one-way (e.g. a one-off operation)",
    "nie udało się odczytać stanu po zmianie": "failed to read the state after the change",
    "system zgłasza stan {state} mimo wykonania poleceń — zmianę prawdopodobnie blokuje zasada grupowa, ochrona systemu lub brak uprawnień":
        "the system reports {state} even though the commands ran — the change is most likely blocked by a group policy, system protection or insufficient privileges",
    "brak kopii — użyto domyślnych wartości wyłączających":
        "no backup — the default off values were used",
    "włączonego": "enabled",
    "wyłączonego": "disabled",
    "Wczytano stan {total} opcji: {on} włączonych": "Loaded the state of {total} options: {on} enabled",
    "Wczytano stan {total} opcji: {on} włączonych, {unknown} nieznanych":
        "Loaded the state of {total} options: {on} enabled, {unknown} unknown",
    "Zakończono: {ok} pomyślnie, {failed} z błędem": "Finished: {ok} succeeded, {failed} failed",
    "Przywracanie: {title}": "Restoring: {title}",
    "przywracanie {title}": "restoring {title}",
    "Zmiana {count} opcji…": "Changing {count} options…",
    "Zostanie zastosowanych {count} opcji.": "{count} options will be applied.",
    "Utworzony będzie punkt przywracania systemu.": "A system restore point will be created.",
    "Zestaw obejmuje opcje oznaczone jako ryzykowne.": "The set includes options marked as risky.",
    "Kontynuować?": "Continue?",
    "{title}: wymagane uprawnienia administratora.": "{title}: administrator privileges required.",

    # --- Defender
    "Microsoft Defender Antivirus jest niedostępny": "Microsoft Defender Antivirus is unavailable",
    "nieznana reguła ASR: {key}": "unknown ASR rule: {key}",
    "brak poprawnych reguł do ustawienia": "no valid rules to set",
    "Zaktualizowano {count} reguł ASR": "Updated {count} ASR rules",
    "{rule}: oczekiwano {expected}, jest {actual}": "{rule}: expected {expected}, got {actual}",
    "prawdopodobnie blokuje to Ochrona przed modyfikacją (Tamper Protection). Wyłącz ją w: Bezpieczeństwo Windows, Ochrona przed wirusami, Zarządzanie ustawieniami.":
        "This is most likely blocked by Tamper Protection. Turn it off in: Windows Security, Virus & threat protection, Manage settings.",
    "Wykryto włączoną Ochronę przed modyfikacją (Tamper Protection) — to najczęstsza przyczyna. Wyłącz ją w aplikacji Bezpieczeństwo Windows.":
        "Tamper Protection is enabled — this is the most common cause. Turn it off in the Windows Security app.",
    "brak uprawnień do zapisu — Ochrona przed modyfikacją (Tamper Protection) lub aktywny antywirus blokuje tę zmianę. Wyłącz ją tymczasowo w Zabezpieczeniach Windows i uruchom instalację ponownie.":
        "Access denied — Tamper Protection or an active antivirus is blocking this change. Temporarily turn it off in Windows Security and run the installation again.",
    "Wybrano wyłączenie Microsoft Defender. To nie jest komunikat o wirusie: aktywny antywirus lub Ochrona przed modyfikacją (Tamper Protection) może blokować część akcji. Aby instalacja mogła się zakończyć, wyłącz ochronę w czasie instalacji (Bezpieczeństwo Windows → Ochrona przed wirusami i zagrożeniami → Zarządzaj ustawieniami), a po instalacji włącz ją ponownie.":
        "Microsoft Defender disable is selected. This is not a virus warning: an active antivirus or Tamper Protection may block some actions. To complete the installation, temporarily turn protection off (Windows Security → Virus & threat protection → Manage settings), then turn it on again afterwards.",
    "Wyłączona": "Disabled",
    "Audyt (loguje, nie blokuje)": "Audit (logs, does not block)",
    "Blokowanie": "Block",

    # --- zasilanie
    "plan najwyższej wydajności": "ultimate performance plan",
    "plany zasilania": "power plans",
    "już aktywny ({name})": "already active ({name})",
    "aktywowano plan {guid}": "activated plan {guid}",
    "nieprawidłowy GUID planu: {guid}": "invalid plan GUID: {guid}",
    "system nie udostępnia planu najwyższej wydajności (wymagany Windows 10 1803+ / Windows 11)":
        "the system does not offer the ultimate performance plan (Windows 10 1803+ / Windows 11 required)",
    "przywrócono plan zrównoważony": "restored the balanced plan",
    ", usunięto {removed} zbędnych kopii planu": ", removed {removed} redundant plan copies",
    "zasilanie AC": "AC power",
    "ustawiono brak usypiania przy zasilaniu sieciowym": "sleep on AC power disabled",
    "szybkie uruchamianie wyłączone": "fast startup disabled",
    "szybkie uruchamianie włączone": "fast startup enabled",

    # --- NTFS / powloka
    "fsutil zgłosił sukces, ale rejestr nadal pokazuje poprzedni stan":
        "fsutil reported success, but the registry still shows the previous state",
    "Eksplorator uruchomiony ponownie": "Explorer restarted",
    "usunięto {files} plików, zwolniono {mb:.1f} MB": "removed {files} files, freed {mb:.1f} MB",
    "czyszczenie": "cleaning",
    "zadanie nie było obecne": "the task was not present",
    "zadanie nie pojawiło się w harmonogramie": "the task did not appear in the scheduler",
    "nie udało się zapisać skryptu: {error}": "failed to write the script: {error}",
    "Windows ogranicza tworzenie punktów do jednego na 24 godziny na proces. Sprawdź listę punktów: być może utworzono go wcześniej.":
        "Windows limits restore point creation to one per 24 hours per process. Check the point list: it may have been created earlier.",
    "ochrona systemu jest wyłączona i nie udało się jej włączyć: {message}":
        "system protection is disabled and could not be enabled: {message}",
    "nieznany panel: {label}": "unknown panel: {label}",

    # --- zapora
    "wyłączenie zapory systemowej nie jest wspierane": "disabling the system firewall is not supported",
    "wyłączenie zapory systemowej nie jest wspierane — obniża bezpieczeństwo bez zysku wydajności":
        "disabling the system firewall is not supported — it lowers security with no performance gain",

    # --- argumenty CLI i smoke test
    "Narzędzie do prywatności, bezpieczeństwa i optymalizacji Windows 10/11.":
        "A privacy, security and optimisation tool for Windows 10/11.",
    "nie próbuj uruchamiać ponownie z uprawnieniami administratora":
        "do not attempt to restart with administrator privileges",
    "zbierz raport diagnostyczny do pliku i zakończ (tryb bez interfejsu)":
        "collect a diagnostics report to a file and exit (headless mode)",
    "zbuduj okno, policz elementy interfejsu i zakończ (weryfikacja builda)":
        "build the window, count UI elements and exit (build verification)",
    "ścieżka zapisu raportu (domyślnie katalog ustawień aplikacji)":
        "report output path (defaults to the application settings directory)",
    "ścieżka pliku z wynikiem --smoke-test": "output file path for --smoke-test",
    "nie udało się zapisać raportu: {exc}": "failed to save the report: {exc}",
    "nie udało się zapisać wyniku: {exc}": "failed to save the result: {exc}",
    "wersja": "version",
    "zakładki": "tabs",
    "opcje w katalogu": "options in catalog",
    "wiersze UI": "UI rows",
    "etykiety": "labels",
    "przyciski": "buttons",
    "ikona ok": "icon ok",
    "akcje playbooka": "playbook actions",
    "brakujące programy": "missing programs",
    "brak programów wymaganych przez playbook: {lista}":
        "programs required by the playbook are missing: {lista}",
    "{app} {version}": "{app} {version}",
    "{status} — {app}": "{status} — {app}",
    "{title} ({percent}%) — {app}": "{title} ({percent}%) — {app}",

    # --- Pulpit i Diagnostyka
    "Aplikacja odczytuje rzeczywisty stan ustawień systemu i pozwala je zmieniać z zapisem kopii przed każdą modyfikacją. Żadna zmiana nie jest stosowana bez weryfikacji odczytem zwrotnym.":
        "The application reads the actual state of system settings and lets you change them, saving a backup before each modification. No change is applied without read-back verification.",
    "Aplikacja działa bez uprawnień administratora — zmiany systemowe nie zostaną zapisane. Odczyt stanu i raport działają normalnie.":
        "The application is running without administrator privileges — system changes will not be saved. State reading and reports still work normally.",
    "Aplikacja działa bez podwyższonych uprawnień, więc zmiany systemowe nie zostaną zapisane.\n\nZamknij aplikację i uruchom ją ponownie z menu kontekstowego: Uruchom jako administrator.":
        "The application runs without elevated privileges, so system changes will not be saved.\n\nClose the application and start it again from the context menu: Run as administrator.",
    "Stosuje {count} bezpiecznych opcji: prywatność, DNS AdGuard przez DoH, podstawowe reguły ASR, ograniczenie telemetrii, optymalizacje dysku i sieci. Pomija wszystkie opcje oznaczone jako ryzykowne.":
        "Applies {count} safe options: privacy, AdGuard DNS over DoH, basic ASR rules, reduced telemetry, disk and network optimisations. It skips every option marked as risky.",
    "{count} opcji bez ryzykownych": "{count} options, none risky",
    "Obejmuje także opcje ryzykowne — przeczytaj ich opisy":
        "Also includes risky options — read their descriptions",
    "Punkt przywracania to najprostszy sposób wycofania wszystkich zmian naraz. Wymaga włączonej ochrony systemu na dysku C:.":
        "A restore point is the simplest way to roll back all changes at once. It requires system protection to be enabled on drive C:.",
    "Tworzy zadanie w Harmonogramie zadań uruchamiane z opóźnieniem po starcie. Skrypt mieszka w ProgramData, nie w Temp, więc nie zniknie po czyszczeniu dysku.":
        "Creates a Task Scheduler task that runs with a delay after startup. The script lives in ProgramData, not Temp, so it will not disappear after a disk cleanup.",
    "Wyczyść pamięć DNS": "Clear the DNS cache",
    "Odczytuje Defender, zaporę, DNS, dyski, usługi i reguły ASR":
        "Reads Defender, the firewall, DNS, disks, services and ASR rules",
    "Tryb audytu loguje zdarzenia bez blokowania — bezpieczny sposób na sprawdzenie, czy reguły ASR nie zakłócą pracy przed włączeniem blokowania.":
        "Audit mode logs events without blocking — a safe way to check whether ASR rules would disrupt your work before enabling blocking.",
    "Raport zbiera stan w kilku wywołaniach systemowych (Defender, zapora, DNS, dyski). Zajmuje to zwykle 20-40 sekund i działa w tle — interfejs pozostaje responsywny.":
        "The report collects state through a few system calls (Defender, firewall, DNS, disks). It usually takes 20-40 seconds and runs in the background — the interface stays responsive.",
    "Raport nie został zebrany.": "The report was not collected.",

    # --- panele systemowe
    "Menedżer urządzeń": "Device Manager",
    "Zapora Windows": "Windows Firewall",
    "Podgląd zdarzeń": "Event Viewer",
    "Zasady grupy": "Group Policy",
    "Edytor rejestru": "Registry Editor",
    "Ustawienia prywatności": "Privacy settings",
    "Zasilanie i bateria": "Power and battery",
    "Pamięć i magazyn": "Memory and storage",
    "Sieć i internet": "Network and internet",
    "Bezpieczeństwo Windows": "Windows Security",
    "Informacje o systemie": "System Information",
    "Monitor zasobów": "Resource Monitor",
    "Panel sterowania": "Control Panel",
})

# --------------------------------------------------------------------------- #
# Konfigurator instalatora (zakładka priorytetowa)
# --------------------------------------------------------------------------- #

MESSAGES_EN.update({
    "Konfigurator instalatora": "Installer configurator",
    "Wybierz opcje, które mają zostać zastosowane podczas instalacji. "
    "Podsumowanie po prawej pokazuje liczbę akcji, oznaczenia ryzyka "
    "i wymagane ponowne uruchomienia — zanim cokolwiek zostanie zapisane.":
        "Choose the options to apply during installation. The summary on the right "
        "shows the number of actions, risk marks and required restarts — before "
        "anything is written.",
    "Podsumowanie wyboru": "Selection summary",
    "Katalog źródłowy i docelowy": "Source and target directories",
    "Przeglądaj…": "Browse…",
    "Eksportuj playbook": "Export playbook",
    "Zapisuje playbook.conf, Configuration/custom.yml i pliki pomocnicze "
    "do wskazanego katalogu, z przepisanymi nazwami marki.":
        "Writes playbook.conf, Configuration/custom.yml and the helper files "
        "to the selected directory, with brand names rewritten.",
    "Podgląd custom.yml": "Preview custom.yml",
    "Zapisz wybór": "Save selection",

    # --- podsumowanie ---
    "Zakładki konfiguratora: {count}": "Configurator pages: {count}",
    "Wybrane opcje: {count}": "Selected options: {count}",
    "Akcje instalatora: {count}": "Installer actions: {count}",
    "Wybrane:": "Selected:",
    "Wymaga ponownego uruchomienia:": "Requires a restart:",
    "Wymaga ponownego uruchomienia komputera.": "Requires a computer restart.",
    "Liczba akcji instalatora: {count}": "Installer actions: {count}",
    "Uwaga: ": "Warning: ",
    "RYZYKO": "RISKY",
    "RESTART": "RESTART",
    "Wybór jest niekompletny: ": "The selection is incomplete: ",
    "Zaznaczono {count} opcji oznaczonych jako ryzykowne. "
    "Przeczytaj ich opisy przed eksportem — część zmian jest "
    "trudna do cofnięcia bez ponownej instalacji systemu.":
        "{count} options marked as risky are selected. Read their descriptions "
        "before exporting — some changes are hard to undo without reinstalling "
        "the system.",

    # --- ścieżki ---
    "Wskaż katalog źródłowy zawierający Configuration\\custom.yml i Executables.":
        "Select a source directory containing Configuration\\custom.yml and Executables.",
    "W katalogu źródłowym brakuje Configuration\\custom.yml.":
        "The source directory is missing Configuration\\custom.yml.",
    "W katalogu źródłowym brakuje katalogu Executables.":
        "The source directory is missing the Executables folder.",
    "Katalog źródłowy wygląda na kompletny.": "The source directory looks complete.",
    "Wskaż istniejący katalog źródłowy.": "Select an existing source directory.",
    "Wskaż katalog docelowy.": "Select a target directory.",
    "Wybierz katalog źródłowy": "Choose the source directory",
    "Wybierz katalog docelowy": "Choose the target directory",
    "Brak katalogu źródłowego z Configuration\\custom.yml.":
        "No source directory with Configuration\\custom.yml.",

    # --- eksport i podgląd ---
    "Eksport playbooka: {options} opcji, {actions} akcji → {target}":
        "Exporting playbook: {options} options, {actions} actions → {target}",
    "Eksport wstrzymany: ": "Export aborted: ",
    "Podgląd nie powiódł się: {message}": "Preview failed: {message}",
    "Podgląd: {kept} z {total} akcji trafi do instalatora.":
        "Preview: {kept} of {total} actions will be included in the installer.",
    "eksport playbooka": "playbook export",
    "pozostałości starej marki: {count}": "old brand remnants: {count}",
    "Nie zapisano wyboru: ": "Selection not saved: ",
    "Zapisano wybór konfiguratora.": "Configurator selection saved.",
    "Nie udało się zapisać wyboru.": "Failed to save the selection.",

    # --- komunikaty modułu installer.py ---
    "skopiowano {files} plików": "copied {files} files",
    "przepisano {files}": "rewrote {files}",
    "zmieniono nazwy {files}": "renamed {files}",
    "akcje {kept}/{total}": "actions {kept}/{total}",
    "niepoprawny wybór opcji: {problems}": "invalid option selection: {problems}",
})

# --------------------------------------------------------------------------- #
# Nazwy i opisy regul ASR (uzywane w komunikatach weryfikacji przez i18n.t())
# --------------------------------------------------------------------------- #

MESSAGES_EN.update({
    "Blokuj pliki wykonywalne z poczty i webmaila": "Block executable files from email and webmail",
    "Blokuj tworzenie procesów potomnych przez Office": "Block Office applications from creating child processes",
    "Blokuj tworzenie plików wykonywalnych przez Office": "Block Office applications from creating executable files",
    "Blokuj wstrzykiwanie kodu przez Office": "Block Office applications from injecting code",
    "Blokuj wywołania Win32 API z makr Office": "Block Win32 API calls from Office macros",
    "Blokuj tworzenie procesów przez aplikacje komunikacyjne Office": "Block process creation by Office communication apps",
    "Zaawansowana ochrona przed ransomware": "Advanced ransomware protection",
    "Blokuj zaciemnione skrypty": "Block obfuscated scripts",
    "Blokuj pobrane pliki uruchamiane przez JS/VBS": "Block downloaded files launched by JS/VBS",
    "Blokuj rzadko występujące pliki wykonywalne": "Block rarely seen executable files",
    "Blokuj kradzież poświadczeń z LSASS": "Block credential theft from LSASS",
    "Blokuj skopiowane lub podszywające się narzędzia systemowe": "Block copied or impersonated system tools",
    "Blokuj procesy z PsExec i WMI": "Block processes from PsExec and WMI",
    "Blokuj trwałość przez subskrypcje zdarzeń WMI": "Block persistence through WMI event subscriptions",
    "Blokuj niezaufane procesy z USB": "Block untrusted processes from USB",
    "Blokuj nadużycia podatnych, podpisanych sterowników": "Block abuse of vulnerable signed drivers",
    "Blokuj restart do trybu awaryjnego": "Block rebooting into Safe Mode",
    "Blokuj tworzenie procesów potomnych przez Adobe Reader": "Block Adobe Reader from creating child processes",
    "Blokuj tworzenie webshelli na serwerach": "Block webshell creation on servers",

    "Uniemożliwia uruchamianie .exe, .dll, .scr i skryptów pobranych przez klienta poczty lub webmail. Najczęstszy wektor dostarczenia ransomware.":
        "Prevents .exe, .dll, .scr and scripts downloaded through a mail client or webmail from running. The most common ransomware delivery vector.",
    "Zabrania Wordowi, Excelowi, PowerPointowi i Outlookowi uruchamiać inne programy. Blokuje makra tworzące cmd.exe, powershell.exe czy rundll32.exe.":
        "Stops Word, Excel, PowerPoint and Outlook from launching other programs. Blocks macros that spawn cmd.exe, powershell.exe or rundll32.exe.",
    "Zabrania aplikacjom Office zapisywać na dysk plików .exe, .dll i skryptów.":
        "Stops Office applications from writing .exe, .dll and script files to disk.",
    "Zabrania aplikacjom Office wstrzykiwać kod do innych procesów.":
        "Stops Office applications from injecting code into other processes.",
    "Odcina makrom VBA dostęp do API Win32 używanego do pobierania payloadu.":
        "Cuts off VBA macros from the Win32 API used to download payloads.",
    "Dotyczy Outlooka i Teams - blokuje uruchamianie procesów potomnych.":
        "Applies to Outlook and Teams — blocks spawning of child processes.",
    "Blokuje nieznane pliki wykonywalne i procesy uruchamiające się z katalogów podejrzanych o dystrybucję ransomware. Wymaga włączonej ochrony chmurowej.":
        "Blocks unknown executable files and processes launching from directories associated with ransomware distribution. Requires cloud protection to be enabled.",
    "Wykrywa skrypty PowerShell, JavaScript i VBScript z cechami zaciemniania (kodowanie base64, dynamiczne Invoke-Expression, upakowany kod).":
        "Detects PowerShell, JavaScript and VBScript scripts with obfuscation characteristics (base64 encoding, dynamic Invoke-Expression, packed code).",
    "Zabrania skryptom JS i VBScript uruchamiać pobrane pliki wykonywalne.":
        "Stops JS and VBScript scripts from running downloaded executable files.",
    "Blokuje .exe/.dll/.scr, które nie są popularne w ekosystemie Microsoft, są bardzo nowe albo nie figurują na zaufanej liście. Skuteczne, ale może dawać fałszywe alarmy przy niszowym oprogramowaniu - warto najpierw włączyć tryb Audyt.":
        "Blocks .exe/.dll/.scr files that are not popular in the Microsoft ecosystem, are very new, or are not on a trusted list. Effective, but can raise false positives with niche software — enable Audit mode first.",
    "Zapobiega otwieraniu procesu lsass.exe przez inne programy - blokuje zrzucanie haseł i hashy NTLM narzędziami typu Mimikatz.":
        "Prevents other programs from opening lsass.exe — blocks dumping passwords and NTLM hashes with tools such as Mimikatz.",
    "Wykrywa pliki podszywające się pod narzędzia systemowe (PsExec, WMIC) uruchamiane z nietypowych lokalizacji.":
        "Detects files impersonating system tools (PsExec, WMIC) that are run from unusual locations.",
    "Blok zdalny przez PsExec/WMI to typowa technika lateral movement. Nie włączaj, jeśli używasz narzędzi do zdalnego zarządzania.":
        "Remote execution through PsExec/WMI is a typical lateral movement technique. Do not enable if you use remote administration tools.",
    "Uniemożliwia malware utrwalenie się przez filtry i konsumenty zdarzeń WMI.":
        "Prevents malware from persisting through WMI event filters and consumers.",
    "Zabrania uruchamiania niepodpisanych plików z pendrive'ów i dysków zewnętrznych.":
        "Stops unsigned files from running on USB sticks and external drives.",
    "Chroni przed techniką BYOVD - ładowaniem legalnie podpisanych, ale podatnych sterowników w celu wyłączenia zabezpieczeń. Może wymagać listy wykluczeń przy starszym sprzęcie.":
        "Protects against the BYOVD technique — loading legitimately signed but vulnerable drivers in order to disable security software. May need an exclusion list on older hardware.",
    "Zapobiega wymuszaniu trybu awaryjnego, w którym Defender jest wyłączony - technika używana do usunięcia ochrony przed zaszyfrowaniem plików.":
        "Prevents forcing Safe Mode, where Defender is disabled — a technique used to remove protection before encrypting files.",
    "Zabrania Adobe Readerowi uruchamiać inne programy - wektor przez złośliwe PDF.":
        "Stops Adobe Reader from launching other programs — a vector through malicious PDFs.",
    "Dotyczy serwerów WWW (IIS) - blokuje zapisywanie webshelli przez proces serwera.":
        "Applies to web servers (IIS) — blocks the server process from writing webshells.",

    # --- panele pokrywajace sie nazwa z grupa opcji: ``i18n.t()`` szuka w
    #     MESSAGE_EN, wiec musza tu byc osobno - inaczej zostalyby po polsku
    #     przy jezyku angielskim.
    "Usługi": "Services",
    "Windows Update": "Windows Update",

    # --- konfigurator instalatora: podsumowanie wyboru ---
    "Strony konfiguratora: {count}": "Configurator pages: {count}",
    "Zaznaczone przełączniki: {count}": "Selected toggles: {count}",
    "Zaznaczone:": "Selected:",
    "Zaznaczono {count} opcji oznaczonych jako ryzykowne. "
    "Przeczytaj ich opisy przed uruchomieniem — część zmian jest "
    "trudna do cofnięcia bez ponownej instalacji systemu.":
        "{count} options marked as risky are selected. Read their descriptions "
        "before running — some changes are hard to undo without reinstalling "
        "the system.",
    "Operacja zbiorcza przerwana: {message}": "Bulk operation interrupted: {message}",
    "Błąd opcji w operacji zbiorczej: {message}":
        "Option error in the bulk operation: {message}",
    "wyjątek: {exc}": "exception: {exc}",

    # --- wykonanie playbooka ---
    "[podgląd] ": "[dry run] ",
    "przerwano po {done} z {total} akcji": "cancelled after {done} of {total} actions",
    "przerwano z powodu błędu po {done} z {total} akcji":
        "aborted due to an error after {done} of {total} actions",
    "akcje: {ok} wykonane, {failed} z błędem, {skipped} pominięte (z {total})":
        "actions: {ok} done, {failed} failed, {skipped} skipped (of {total})",
    "nieobsługiwany typ akcji: {tag}": "unsupported action type: {tag}",
    "nieznany klucz główny: {path}": "unknown root key: {path}",
    "zapisano, ale odczyt zwraca {actual} (oczekiwano {expected})":
        "written, but read-back returns {actual} (expected {expected})",
    "pominięto: operacja nieobsługiwana": "skipped: unsupported operation",
    "nie udało się utworzyć klucza": "failed to create the key",
    "nie udało się usunąć klucza": "failed to delete the key",
    "brak nazwy usługi": "missing service name",
    "brak nazwy procesu": "missing process name",
    "brak programu do uruchomienia": "missing program to run",
    "brak polecenia": "missing command",
    "brak skryptu": "missing script",
    "brak ścieżki": "missing path",
    "uruchomiono (bez oczekiwania)": "started (not waiting)",
    "ścieżka już nie istnieje": "the path no longer exists",
    "proces nie działał": "the process was not running",
    "nie znaleziono programu: {exe}": "program not found: {exe}",
    "tryb startu ustawiony; zatrzymanie: {msg}": "startup mode set; stop result: {msg}",
    "brak MinSudo.exe w katalogu Executables — pominięto akcję":
        "MinSudo.exe is missing from the Executables directory — action skipped",
    "ostrzeżenie": "warning",
    "nie udało się przygotować playbooka": "failed to prepare the playbook",

    # --- DNS: weryfikacja rodzin adresów i resolver zapasowy ---
    "Serwer IPv6 {server} nie odpowiada ({detail}) — adresy IPv6 zostaną pominięte, "
    "konfiguracja IPv4 działa dalej.":
        "IPv6 server {server} is not responding ({detail}) — IPv6 addresses will be "
        "skipped, IPv4 configuration keeps working.",
    "Przywracanie migawki nie powiodło się — próbuję resolvera zapasowego.":
        "Restoring the snapshot failed — trying a fallback resolver.",
    "Ustawiono resolver zapasowy {provider}.": "Fallback resolver {provider} was applied.",
    "Resolver zapasowy również nie odpowiada: {message}":
        "The fallback resolver did not respond either: {message}",
    "żaden resolver zapasowy nie odpowiedział": "no fallback resolver responded",

    # --- Pulpit: lista znalezionych problemów ---
    "Sprawdź teraz": "Check now",
    "Pełna diagnostyka": "Full diagnostics",
    "Sprawdzanie…": "Checking…",
    "Raport nie został jeszcze zebrany. Użyj przycisku poniżej.":
        "No report has been collected yet. Use the button below.",
    "Trwa analiza systemu — to może potrwać kilkadziesiąt sekund.":
        "System analysis is running — this may take a few dozen seconds.",
    "Nie udało się zebrać raportu: {message}": "Failed to collect the report: {message}",
    "Analiza problemów nie powiodła się: {message}":
        "The problem analysis failed: {message}",
    "Nie znaleziono problemów wymagających uwagi.":
        "No problems requiring attention were found.",
    "Nie wykryto problemów. Pełną analizę uruchom przyciskiem „Sprawdź teraz”.":
        "No problems detected. Run the full analysis with the “Check now” button.",
    "Ocena {score}/100": "Score {score}/100",
    "{count} problemów, ocena {score}/100": "{count} problems, score {score}/100",
    "…oraz {count} kolejnych — pełna lista w zakładce Diagnostyka.":
        "…and {count} more — see the full list in the Diagnostics tab.",
    "{area}: {title}": "{area}: {title}",
    "Przejdź do opcji": "Go to option",
    "{count} opcji bez odczytanego stanu": "{count} options with unknown state",
    "{area}: nie udało się odczytać stanu": "{area}: state could not be read",
    "Zakładka diagnostyki jest niedostępna.": "The diagnostics tab is unavailable.",

    # --- Sieć: zakres zmiany DNS ---
    "Tylko karta z aktywnym połączeniem": "Only the active connection",
    "Ustawia DNS wyłącznie na karcie, przez którą wychodzi ruch domyślny. "
    "Dzięki temu karta zapasowa (Wi-Fi obok kabla, VPN) nie przejmie zapytań DNS.":
        "Sets DNS only on the adapter carrying the default route, so a backup "
        "adapter (Wi-Fi next to Ethernet, VPN) cannot take over DNS queries.",
    "Napraw połączenie": "Repair connection",
    "Przywraca DHCP, czyści pamięć DNS i sprawdza łączność. "
    "Użyj, gdy po zmianie DNS internet przestał działać.":
        "Restores DHCP, flushes the DNS cache and checks connectivity. "
        "Use it when the internet stopped working after a DNS change.",
    "Naprawa połączenia wymaga uprawnień administratora.":
        "Repairing the connection requires administrator rights.",
    "Naprawa konfiguracji DNS…": "Repairing the DNS configuration…",
    "naprawa połączenia": "connection repair",
    "naprawiono": "repaired",

    # --- DNS: naprawa połączenia i obsługa starszych wersji Windows ---
    "ta wersja Windows nie obsługuje cmdletów DoH — pozostaje zwykły DNS":
        "this Windows version does not support the DoH cmdlets — plain DNS remains",
    "Karty objęte naprawą: {aliases}": "Adapters being repaired: {aliases}",
    "Brak kart sieciowych do naprawy.": "No network adapters to repair.",
    "Nie udało się przywrócić DHCP: {message}": "Failed to restore DHCP: {message}",
    "Czyszczenie pamięci DNS zwróciło błąd: {message}":
        "Flushing the DNS cache returned an error: {message}",
    "Test rozwiązywania nazw: OK ({detail}).": "Name resolution test: OK ({detail}).",
    "Po przywróceniu DHCP nazwy nadal nie są rozwiązywane ({detail}).":
        "After restoring DHCP, names are still not resolved ({detail}).",
    "nie udało się zapisać kopii stanu: {exc}": "failed to save the state backup: {exc}",
    "Trwa inna operacja — poczekaj na jej zakończenie i spróbuj ponownie.":
        "Another operation is in progress — wait for it to finish and try again.",

    # --- wykonanie usług, zadań i reguł zapory ---
    "usługa {name} nie istnieje w tym systemie":
        "service {name} does not exist in this system",
    "brak uprawnień do zmiany usługi {name} — uruchom aplikację jako administrator":
        "no permission to change service {name} — run the app as administrator",
    "zadanie {name} nie istnieje w tym systemie":
        "task {name} does not exist in this system",
    "pominięto {count} akcji nieobsługiwanych w tym systemie":
        "skipped {count} actions not supported in this system",
    "ta grupa reguł zapory nie istnieje w tym systemie":
        "this firewall rule group does not exist in this system",

    # --- konfigurator: wbudowany instalator ---
    "Wybierz zmiany, które mają zostać zastosowane. Po prawej widzisz "
    "ocenę optymalizacji i dokładną listę etapów — instalacja wykonuje "
    "je bezpośrednio, bez plików playbooka.":
        "Select the changes to apply. On the right you can see the optimization "
        "score and the exact list of stages — installation applies them directly, "
        "without playbook files.",
    "INSTALACJA": "INSTALLATION",
    "Ocena optymalizacji": "Optimization score",
    "Zainstaluj teraz": "Install now",
    "Wykonuje wybrane zmiany bezpośrednio w systemie — bez zewnętrznego kreatora":
        "Applies the selected changes directly to the system — no external wizard",
    "{stages} etapów · {actions} akcji · {risky} ryzykownych · {restarts} wymaga restartu":
        "{stages} stages · {actions} actions · {risky} risky · {restarts} need a restart",
    "Uwaga — Project Sentinel modyfikuje system Windows":
        "Warning — Project Sentinel modifies Windows",
    "Ta operacja mocno zmienia działanie Windows. "
    "Nie jest to zwykłe ustawienie aplikacji.":
        "This operation heavily modifies how Windows works. "
        "It is not a regular application setting.",
    "Zostanie wykonanych {count} etapów i {actions} akcji systemowych:":
        "{count} stages and {actions} system actions will be performed:",
    "Przed instalacją zalecany jest punkt przywracania systemu. Kontynuować?":
        "A system restore point is recommended before installing. Continue?",
    "Przed instalacją zalecany jest punkt przywracania systemu.":
        "A system restore point is recommended before installing.",
    "UWAGA": "WARNING",
    "Instaluj": "Install",
    "Anuluj": "Cancel",
    "Instalacja w toku…": "Installation in progress…",
    "Instalacja: {stages} etapów, {actions} akcji.":
        "Installation: {stages} stages, {actions} actions.",
    "Krok {current}/{total}: {title}": "Step {current}/{total}: {title}",
    "Instalacja przerwana przez użytkownika.": "Installation cancelled by the user.",
    "Instalacja przerwana z powodu błędu — szczegóły w logu.":
        "Installation aborted due to an error — see the log for details.",
    "Instalacja zakończona: {ok} wykonanych, {failed} z błędem, {skipped} pominiętych.":
        "Installation finished: {ok} done, {failed} failed, {skipped} skipped.",
    "Część akcji została pominięta lub zablokowana — najczęściej "
    "robi to aktywny antywirus albo Ochrona przed modyfikacją "
    "(Tamper Protection). Wyłącz ją tymczasowo, dodaj wyjątek dla "
    "folderu aplikacji i uruchom instalację ponownie. Program nie "
    "jest wirusem.":
        "Some actions were skipped or blocked — this is usually caused by "
        "an active antivirus or Tamper Protection. Disable it temporarily, "
        "add an exclusion for the application folder and run the "
        "installation again. The program is not a virus.",
    "Etapy instalacji:": "Installation stages:",
    "Nie wybrano żadnych zmian. Zaznacz opcje po lewej stronie.":
        "No changes selected. Choose options on the left.",
    "W tym {count} zmian ryzykownych. Część z nich trudno cofnąć "
    "bez ponownej instalacji systemu.":
        "Including {count} risky changes. Some are hard to undo without "
        "reinstalling the system.",
    "Po instalacji wymagane będzie ponowne uruchomienie komputera ({count} zmian).":
        "A restart will be required after installation ({count} changes).",
    "Instalacja wymaga uprawnień administratora.":
        "Installation requires administrator rights.",
    "Nie wybrano żadnych zmian do zainstalowania.":
        "No changes selected for installation.",
    "Instalacja anulowana.": "Installation cancelled.",
    "Wybrano {count} zmian oznaczonych jako ryzykowne. "
    "Przeczytaj ich opisy — część jest trudna do cofnięcia.":
        "{count} changes marked as risky are selected. Read their descriptions — "
        "some are hard to undo.",
    "Instalacja wstrzymana: ": "Installation paused: ",
    "Wybrane opcje:": "Selected options:",

    # --- Pulpit: dwie kolumny problemów i diagnostyka ---
    "Rzeczywisty stan ustawień Windows, wykryte problemy i zalecany zestaw "
    "zmian. Każda modyfikacja jest poprzedzona kopią stanu i weryfikowana "
    "odczytem zwrotnym.":
        "The actual state of Windows settings, detected problems and the recommended "
        "set of changes. Every modification is preceded by a state backup and "
        "verified by reading it back.",
    "Do naprawy": "To fix",
    "Problemy, które obniżają bezpieczeństwo lub wydajność.":
        "Problems that lower security or performance.",
    "Uwagi i stan": "Notes and state",
    "Informacje, ostrzeżenia i pozycje już zabezpieczone.":
        "Information, warnings and items already secured.",
    "Analiza trwa zwykle 20-40 sekund i działa w tle. "
    "Interfejs pozostaje responsywny.":
        "The analysis usually takes 20-40 seconds and runs in the background. "
        "The interface stays responsive.",
    "Uruchom pełną diagnostykę": "Run full diagnostics",
    "Tryb audytu ASR": "ASR audit mode",
    "Loguje zdarzenia reguł ASR bez blokowania — bezpieczny test przed włączeniem.":
        "Logs ASR rule events without blocking — a safe test before enabling.",
    "Pełny raport pojawi się tutaj po uruchomieniu analizy.":
        "The full report will appear here after the analysis runs.",
    "Pokaż pełny raport": "Show full report",
    "Ukryj pełny raport": "Hide full report",
    "Analiza w toku…": "Analysis in progress…",
    "Brak problemów wymagających naprawy.": "No problems require fixing.",
    "Brak dodatkowych uwag.": "No additional notes.",
    "Brak wykrytych problemów. Uruchom pełną diagnostykę.":
        "No problems detected. Run full diagnostics.",
    "Nie udało się odczytać stanu": "State could not be read",
    "nie udało się przygotować instalatora": "failed to prepare the installer",

    # --- nagłówek konfiguratora ---
    "PROJECT SENTINEL": "PROJECT SENTINEL",
    "Konfigurator systemu: wybierz zmiany, sprawdź ocenę i zainstaluj "
    "je bezpośrednio z aplikacji.":
        "System configurator: choose changes, check the score and install "
        "them directly from the app.",

    # --- Stan modyfikacji i przywracanie ---
    "Brak wgranych modyfikacji.":
        "No modifications applied.",
    "Stan sprzed modyfikacji został przywrócony ({when}).":
        "The pre-modification state was restored ({when}).",
    "Instalacja przerwana ({when}) — stan można przywrócić.":
        "Installation interrupted ({when}) — the state can be restored.",
    "Instalacja częściowa: {failed} akcji z błędem — stan można przywrócić.":
        "Partial installation: {failed} actions failed — the state can be restored.",
    "Modyfikacja wgrana, ale {changed} z {total} wpisów zmieniono poza instalatorem.":
        "Modification applied, but {changed} of {total} entries were changed outside the installer.",
    "Modyfikacja wgrana: {when} · {actions} akcji":
        "Modification applied: {when} · {actions} actions",
    "brak manifestu instalacji":
        "no installation manifest",
    "stan został już przywrócony":
        "the state has already been restored",
    "przywracanie wartości rejestru ({count})":
        "restoring registry values ({count})",
    "przywracanie kluczy rejestru ({count})":
        "restoring registry keys ({count})",
    "przywracanie usuniętych kluczy ({count})":
        "restoring deleted keys ({count})",
    "przywracanie trybów usług ({count})":
        "restoring service start modes ({count})",
    "przywracanie zadań harmonogramu ({count})":
        "restoring scheduled tasks ({count})",
    "przywrócono {restored} wpisów; problemy: {problems}":
        "restored {restored} entries; problems: {problems}",
    "przywrócono {count} wpisów sprzed instalacji":
        "restored {count} pre-installation entries",
    "nie udało się zapisać stanu sprzed instalacji":
        "failed to save the pre-installation state",
    "nie udało się zapisać manifestu instalacji":
        "failed to save the installation manifest",
    "STAN MODYFIKACJI":
        "MODIFICATION STATE",
    "Przywróć stan sprzed modyfikacji":
        "Restore pre-modification state",
    "Przywraca wartości rejestru, klucze, tryby usług i zadania harmonogramu zapisane przed instalacją.":
        "Restores the registry values, keys, service start modes and scheduled tasks recorded before installation.",
    "Uwaga: {count} zmian nie da się cofnąć (usunięte pliki, pakiety lub usługi).":
        "Note: {count} changes cannot be undone (deleted files, packages or services).",
    "Przywracanie wymaga uprawnień administratora.":
        "Restoring requires administrator rights.",
    "Przywrócić system do stanu sprzed instalacji z {when}?":
        "Restore the system to the state from before the installation of {when}?",
    "Przywróconych zostanie {count} wpisów: wartości i klucze rejestru, tryby usług oraz zadania harmonogramu.":
        "{count} entries will be restored: registry values and keys, service start modes and scheduled tasks.",
    "Nieodwracalne: {count} zmian (usunięte pliki, pakiety lub usługi) nie zostanie odtworzonych.":
        "Irreversible: {count} changes (deleted files, packages or services) will not be recreated.",
    "Zalecany jest punkt przywracania systemu jako dodatkowe zabezpieczenie.":
        "A system restore point is recommended as an additional safeguard.",
    "Przywróć":
        "Restore",
    "Przywracanie…":
        "Restoring…",
    "Przywracanie stanu sprzed instalacji…":
        "Restoring the pre-installation state…",
    "Antywirus może blokować instalację":
        "Your antivirus may block the installation",
    "To nie jest wirus — to lokalne narzędzie konfiguracyjne.":
        "This is not a virus — it is a local configuration tool.",
    "Project Sentinel zmienia ustawienia Windows: zatrzymuje usługi, "
    "zapisuje wartości w rejestrze i usuwa wybrane elementy systemu. "
    "Dlatego Microsoft Defender lub inny antywirus może uznać te "
    "operacje za podejrzane i je zablokować. W logu pojawią się wtedy "
    "komunikaty „kod wyjścia 1” albo „brak uprawnień do zapisu”.":
        "Project Sentinel changes Windows settings: it stops services, writes "
        "registry values and removes selected system components. Microsoft "
        "Defender or another antivirus may therefore treat these operations "
        "as suspicious and block them. The log will then show messages such "
        "as “exit code 1” or “access denied”.",
    "Aby instalacja mogła się zakończyć:\n"
    "1. Tymczasowo wyłącz ochronę w czasie rzeczywistym.\n"
    "2. Wyłącz Ochronę przed modyfikacją (Tamper Protection).\n"
    "3. Dodaj wyjątek dla folderu aplikacji oraz pliku MinSudo.exe.\n"
    "4. Po zakończeniu instalacji włącz ochronę ponownie.":
        "For the installation to complete:\n"
        "1. Temporarily turn off real-time protection.\n"
        "2. Turn off Tamper Protection.\n"
        "3. Add an exclusion for the application folder and MinSudo.exe.\n"
        "4. Turn protection back on when the installation is finished.",
    "Program nie wyłącza antywirusa automatycznie i nie wysyła żadnych "
    "danych do internetu. Wszystkie zmiany wykonuje lokalnie na tym "
    "komputerze.":
        "The program does not disable your antivirus automatically and sends "
        "no data to the internet. All changes are made locally on this "
        "computer.",
    "Rozumiem, kontynuuj":
        "I understand, continue",
    "brak uprawnień do zapisu — uruchom aplikację jako administrator":
        "access denied — run the application as administrator",
})
