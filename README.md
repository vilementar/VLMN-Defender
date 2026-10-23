# VLMN Project Sentinel

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.png">
    <img src="assets/banner-dark.png" alt="VLMN Project Sentinel" width="900">
  </picture>
</p>

<p align="center">
  <b>Prywatność. Bezpieczeństwo. Wydajność.</b><br>
  Natywny klient Windows 10/11 do świadomego sterowania systemem.
</p>

<p align="center">
  <a href="https://github.com/vilementar/project-sentinel/actions"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/vilementar/project-sentinel/ci.yml?branch=main&label=tests&style=flat-square"></a>
  <img alt="Windows 10/11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=flat-square&logo=windows&logoColor=white">
  <img alt="Python 3.14" src="https://img.shields.io/badge/Python-3.14-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="PyQt6" src="https://img.shields.io/badge/PyQt6-6.8%2B-41CD52?style=flat-square&logo=qt&logoColor=white">
  <img alt="Testy" src="https://img.shields.io/badge/testy-372%20passed%20%2B%208%20skipped-2EA043?style=flat-square">
  <a href="LICENSE"><img alt="Licencja MIT" src="https://img.shields.io/badge/licencja-MIT-blue?style=flat-square"></a>
</p>

---

**Project Sentinel** to aplikacja desktopowa (Python 3.14 + PyQt6), która zbiera
w jednym miejscu 109 przełączalnych ustawień Windows 10/11: prywatność,
Defender i reguły ASR, DNS z DoH/DoT, zaporę, wydajność, gry, wygląd
Eksploratora oraz aplikacje i usługi. Każda zmiana jest wykonywana świadomie,
weryfikowana odczytem zwrotnym i może zostać cofnięta.

**Dlaczego warto:** zamiast ukrywać szczegóły, aplikacja pokazuje rzeczywisty stan systemu
(`WŁĄCZONE` / `WYŁĄCZONE` / `NIEZNANE`), zapisuje migawkę przed zmianą i jawnie oznacza
skutki uboczne — 26 opcji jako ryzykowne, 7 jako wymagające restartu.

![Konfigurator z panelem INSTALACJA](docs/screenshot-installer.png)

## Najważniejsze funkcje

- **Wbudowany instalator** — konfigurator po lewej, panel `INSTALACJA` po
  prawej (ocena optymalizacji 0–100, etapy, ostrzeżenia). Playbook jest
  dołączony do aplikacji i wykonywany bez kreatora AME.
- **Diagnostyka na Pulpicie** — dwie kolumny problemów, pełny raport z oceną
  0–100, tryb audytu ASR i eksport do pliku.
- **Weryfikacja każdej zmiany** — odczyt zwrotny, migawki stanu i przywracanie
  dokładnych wartości (także usuwanie kluczy, których wcześniej nie było).
- **Panel `STAN MODYFIKACJI`** — aplikacja porównuje system z manifestem
  instalacji i pokazuje, czy modyfikacja jest wgrana, częściowa, czy już
  przywrócona. Przycisk „Przywróć stan sprzed modyfikacji” cofa rejestr,
  klucze, drzewa, tryby usług i zadania harmonogramu jednym kliknięciem.
- **8 providerów DNS** z DoH/DoT, testem przed i po zmianie oraz automatycznym
  rollbackiem.
- **19 reguł ASR** Defendera (wersja 1.x miała 4, jedna nigdy nie działała).
- **Bezpieczne operacje zbiorcze** — preset „zalecany” obejmuje 56 opcji i
  pomija wszystkie ryzykowne.
- **Polski i angielski** — język wykrywany z języka interfejsu Windows.

## Spis treści

- [Dlaczego powstał projekt](#dlaczego-powstał-projekt)
- [Instalacja](#instalacja)
- [Uruchamianie](#uruchamianie)
- [Kompilacja do `.exe`](#kompilacja-do-exe)
- [Testy i narzędzia](#testy-i-narzędzia)
- [Bezpieczeństwo](#bezpieczeństwo)
- [Układ repozytorium](#układ-repozytorium)
- [Pełny changelog](CHANGELOG.md)

## Dlaczego powstał projekt

Wersja **2.0** powstała przez odtworzenie kodu z oryginalnego pliku
`VLMN.Project.Sentinel.exe` (PyInstaller, Python 3.14, PyQt6) i przepisanie go
od podstaw. Poprawiono wszystkie błędy znalezione w wersji 1.0 — w tym cztery
niezależne usterki, przez które AdGuard DNS okresowo zabierał internet — oraz
rozbudowano aplikację z 3 zakładek i 21 opcji do **9 zakładek i 109 opcji**,
z pełnym tłumaczeniem polsko-angielskim.

Oryginalny plik wykonywalny miał pustą wersję w metadanych (`0.0.0.0`) i
domyślną ikonę PyInstallera. Kod źródłowy `VLMN_Defender.py` nie był dostępny,
więc został odtworzony z bytecode. Pełna lista zmian między wersją 1.x a 2.0
(bugi, zmiany architektury, nowe funkcje, migracja) jest w
[`CHANGELOG.md`](CHANGELOG.md).

| | **1.x** | **2.0** |
|---|---|---|
| Zakładki | 3 | **9** |
| Opcje | 23 opisy (21 z akcją, 2 martwe) | **109** |
| Grupy opcji | 8 | **41** |
| Reguły ASR | 4 (jedna z błędnym GUID) | **19** (wszystkie poprawne) |
| Providery DNS | 1 (AdGuard, czysty UDP) | **8** + DoH/DoT |
| Języki | polski (zaszyty na sztywno) | **polski + angielski** (auto) |
| Wycofywanie zmian | brak | **migawki + przywracanie** |
| Weryfikacja po zmianie | brak | **odczyt zwrotny każdej opcji** |
| Diagnostyka | brak | **raport z oceną 0–100 na Pulpicie** |
| Testy | brak | **380** (372 zaliczonych, 8 pominiętych) |
| `shell=True` | 15 wywołań | **0** |
| Puste `except:` | 13 | **0** |
| Emoji w UI | 14 różnych znaków | **0** |
| HTML w etykietach | 6 znaczników, 4 z `style=` inline | **0** |
| Ikona pliku `.exe` | domyślna ikona PyInstallera | **własna, osadzona w PE** |
| Ikona okna i paska zadań | brak (`vlmn.ico` nie było w archiwum) | **PNG z 10 rozmiarami** |
| Wersja w metadanych exe | `0.0.0.0`, puste pola | **2.0.0.0**, pełne |
| Podnoszenie uprawnień | `ShellExecuteW` **po** `QApplication` | **manifest UAC** |
| Kod | ~3400 instrukcji bytecode, 63 funkcje | **26 500 wierszy** (19 700 aplikacji + 6 000 testów + 900 narzędzi) |

---

## Changelog 2.0

### Naprawione

#### AdGuard DNS — cztery przyczyny utraty internetu

To był najważniejszy problem wersji 1.x. Usterki nakładały się na siebie:

**1. DNS ustawiał się na kartach wirtualnych.** Polecenie iterowało po
`Get-NetAdapter | Where-Object { $_.Status -eq 'Up' }`, czyli obejmowało także
Hyper-V Default Switch, WSL, Bluetooth PAN i Teredo. Po zmianie adaptery
wirtualne zaczynały odpowiadać na zapytania DNS i wygrywały z kartą fizyczną
w tabeli routingu.

```powershell
# 1.x — ustawia DNS na WSZYSTKICH aktywnych kartach, w tym wirtualnych
$interfaces = Get-NetAdapter | Where-Object { $_.Status -eq 'Up' }
foreach ($iface in $interfaces) { Set-DnsClientServerAddress ... }
```

Obecnie zmiana dotyczy wyłącznie kart **fizycznych z bramą domyślną**, a panel
DNS pokazuje listę kart docelowych i pominiętych przed zastosowaniem.

**2. Wyłączanie kasowało DNS na wszystkich interfejsach.** Opcja „wyłącz”
wykonywała `netsh interface ip delete dns "*" all` — dziki wildcard czyścił
konfigurację DNS na *każdym* interfejsie zamiast przywracać DHCP. Karta
zostawała bez resolvera do ręcznej naprawy albo rebootu.

Obecnie: `Set-DnsClientServerAddress -InterfaceIndex @(...) -ResetServerAddresses`
na konkretnych numerach kart, z migawką stanu zapisaną przed zmianą.

**2a. IPv4 i IPv6 nadpisywały się nawzajem (naprawione w 2.0.1).** Cmdlet
`Set-DnsClientServerAddress` ustawia **całą** listę serwerów karty, więc dwa
osobne wywołania (najpierw IPv4, potem IPv6) zostawiały kartę tylko z IPv6.
W sieci bez sprawnego IPv6 oznaczało to brak DNS i brak internetu. Teraz obie
rodziny adresów trafiają do jednego wywołania, a adresy IPv6 dostają wyłącznie
karty z globalnym adresem IPv6.

**2b. DNS zmieniał się na wszystkich kartach internetowych.** Karta zapasowa
(Wi-Fi obok kabla, VPN, drugi Ethernet) mogła przejąć zapytania. Domyślnie
zmieniana jest tylko karta z trasą domyślną; tryb można wyłączyć w panelu DNS.

**2c. Naprawa połączenia.** Przycisk „Napraw połączenie” w zakładce Sieć i DNS
przywraca DHCP, czyści pamięć DNS, weryfikuje rozwiązywanie nazw i w razie
potrzeby ustawia sprawdzony resolver zapasowy — bez restartu.

**3. Brak sprawdzenia, czy serwer w ogóle odpowiada.** Gdy ISP albo router
blokował port 53 do obcych resolverów, komputer tracił DNS natychmiast i bez
ratunku. Obecnie resolver jest testowany **przed** zmianą (jeśli nie odpowiada —
konfiguracja pozostaje nietknięta) oraz **po** zmianie (jeśli przestaje
działać — zmiany wycofują się automatycznie).

**4. Czysty UDP/53 bez szyfrowania i bez IPv6.** Obecnie DNS-over-HTTPS przez
`Add-DnsClientDohServerAddress` ze świadomym fallbackiem do UDP, adresy IPv6,
wybór resolvera (AdGuard Standard / Family / Non-filtering, Cloudflare w trzech
wariantach, Quad9, Google) i trybu transportu.

#### Błędny identyfikator reguły ASR

Reguła „Block Office application from creating child processes” miała GUID
`D4F940AB-401B-4EFC-AADC-3A22E3F7B9AA`. Poprawny kończy się na `ad5f3c50688a`.
`Add-MpPreference` odrzucało regułę, więc **nigdy nie była stosowana** — choć
interfejs pokazywał ją jako dostępną i pozwalał przełączyć.

#### Rozpoznawanie stanu na polskim Windows

Wersja 1.x szukała angielskich podciągów w wyjściu narzędzi, które drukują
komunikaty w języku systemu. Na polskim Windows pięć przełączników pokazywało
stan nieprawdziwy:

| Funkcja 1.x | Szukała | Skutek na polskim Windows |
|---|---|---|
| `is_network_discovery_disabled` | `'UnicastResponseToMulticast'` w `netsh advfirewall` | zawsze „wyłączone” |
| `is_remote_registry_disabled` | `'DISABLED'` / `'STATE'` / `'STOPPED'` w `sc query` | zawsze „wyłączone” |
| `is_last_access_disabled` | `'1'` w wyjściu `fsutil behavior query` | łapało się na numery wersji i etykiety |
| `is_pua_enabled` | `'2'` w wyjściu PowerShell | łapało się na `12`, `20`, numery wersji |
| `is_adguard_dns_active` | — | **brak `return`** w jednej gałęzi → `None` |

Ta ostatnia nie miała `return` w ścieżce pozytywnej, więc zwracała `None` —
przełącznik w UI zachowywał się losowo.

```python
# 1.x — gałąź pozytywna nie zwraca nic
def is_adguard_dns_active():
    try:
        result = subprocess.run('netsh interface ip show dns', shell=True, ...)
        output = result.stdout.lower()
        if not '94.140.14.14' in output:
            try:
                '94.140.14.14' in output          # <- wyrażenie bez efektu
                return '94.140.15.15' in output
            except:
                return False
        # <- brak return: funkcja zwraca None
```

Obecnie stan jest czytany z rejestru, CIM/PowerShell z wynikiem JSON albo z kodów
wyjścia — nigdy z tłumaczonego tekstu. Sondy zwracają stan trójwartościowy
(`WŁĄCZONE` / `WYŁĄCZONE` / `NIEZNANE`), więc aplikacja nie zgaduje, gdy nie da
się odczytać.

#### Plan zasilania „najwyższa wydajność”

```
powercfg -duplicatescheme e9a42b02-...   # tworzy KOPIĘ o NOWYM, losowym GUID
powercfg -setactive      e9a42b02-...    # aktywuje GUID SZABLONU
```

`-duplicatescheme` tworzy kopię planu i nadaje jej nowy GUID, który drukuje na
stdout. GUID podany jako argument to GUID *szablonu*, który na czystym systemie
nie istnieje na liście planów. Drugie polecenie kończyło się błędem albo
aktywowało coś innego, a utworzona kopia zostawała w systemie na zawsze.

Obecnie GUID kopii jest parsowany z wyjścia i to on jest aktywowany; przy
wyłączaniu kopia jest usuwana, a system wraca do planu zrównoważonego.

#### Kolejność podnoszenia uprawnień

`run_as_admin()` było wywoływane **po** `QApplication(sys.argv)` i
`app.setStyle('Fusion')`. Proces zdążył zainicjować Qt, po czym robił
`sys.exit(0)` — na części systemów zostawał wiszący proces lub migające okno.
Kod zwrotny `ShellExecuteW` nie był sprawdzany, a argumenty linii poleceń nie
były przekazywane do podwyższonej kopii.

Obecnie podnoszenie uprawnień załatwia manifest UAC (`requireAdministrator`),
a restart w kodzie jest tylko ścieżką zapasową ze sprawdzeniem wyniku.

#### Checkbox punktu przywracania nic nie robił

Przełącznik „Utwórz Punkt Przywracania Systemu przed startem” był tworzony i
ustawiany na `True`, ale **nie był podłączony do żadnej akcji** — brak
`connect()`. Obecnie tworzy punkt (i włącza wcześniej ochronę systemu, jeśli jest
wyłączona), a wynik trafia do dziennika.

#### Dwie opcje opisane, ale niezaimplementowane

`clean_temp` i `update_defs` miały wpisy w `OPTION_DESCRIPTIONS` (widoczne
w interfejsie z pełnym opisem), ale nie miały żadnych akcji w `ACTION_MAP`.
Kliknięcie kończyło się komunikatem „Brak komendy dla stanu … opcji …”.

#### Ustawienia nigdy się nie zapisywały

`settings.save()` wołał `os.replace()` **wewnątrz** bloku `with`, gdy plik
tymczasowy był jeszcze otwarty. Na Windows kończyło się to `PermissionError`,
więc ustawienia i zapamiętane stany opcji nie były trwałe.

#### Wycieki i błędy interfejsu

- `winreg.OpenKey` bez `try/finally` — wyciek uchwytów kluczy rejestru.
- `self.parent = parent` w `TitleBar` przesłaniało metodę `QWidget.parent()`
  i psuło hierarchię widgetów.
- `mouseMoveEvent` wołał `setGeometry(x, y, w, h)` przy **każdej klatce**
  przeciągania, przeliczając rozmiar okna (drganie); okno dało się przeciągnąć
  poza ekran i zgubić.
- Przełącznik nie obsługiwał klawiatury (brak `focusPolicy`) i zmieniał stan już
  w `mousePressEvent`, więc kliknięcie z przesunięciem też przełączało.
- Animacja przełącznika ustawiała `setEndValue` bez `setStartValue` od bieżącej
  pozycji — przy szybkim klikaniu kulka „skakała”.
- `HideFileExt` zmieniane bez restartu Eksploratora — efekt dopiero po
  wylogowaniu.
- Ikona okna: `os.path.exists('vlmn.ico')` sprawdzała katalog bieżący, a plik
  nie był dołączony do archiwum PyInstaller, więc `setWindowIcon` nigdy nie było
  wołane — okno i pasek zadań pokazywały domyślną ikonę Qt. Sam plik `.exe` miał
  przy tym **domyślną ikonę PyInstallera**, bo spec nie ustawiał własnej.
- Metadane pliku: `FileVersion 0.0.0.0`, puste `ProductName`, `CompanyName`,
  `FileDescription` i `OriginalFilename` (brak zasobu `RT_VERSION`) — we
  właściwościach pliku i w Menedżerze zadań nie dało się rozpoznać programu ani
  jego wersji.
- `QuickActionThread` i `StateCheckThread` były trzymane w `self.quick_worker`
  / `self.state_checker`, więc **każde kolejne kliknięcie nadpisywało poprzedni
  wątek**. Gdy stary jeszcze działał, Python tracił referencję i Qt mogło usunąć
  obiekt w trakcie pracy (`QThread: Destroyed while thread is still running`).
- Odczyt stanu uruchamiał **14 procesów zewnętrznych** przy każdym odświeżeniu
  (siedem `powershell.exe` plus `netsh`, `sc`, `fsutil`, `powercfg`, `schtasks`)
  i blokował interfejs na ~15 s. Brak buforowania oznaczał, że każda zmiana
  zakładki płaciła ten koszt od nowa.
#### Wykonywanie poleceń

Wersja 1.x uruchamiała każde polecenie przez `subprocess.run(cmd, shell=True)`
z konkatenacją stringów (15 takich wywołań) i z pustymi `except:` w 13 miejscach,
które połykały wszystkie błędy bez śladu.

Obecnie:

- argumenty zawsze jako listy — zero `shell=True`, zero ryzyka wstrzyknięcia
  polecenia i zero problemów z cytowaniem,
- `CREATE_NO_WINDOW` — w aplikacji GUI nie migają okna konsoli,
- PowerShell przez `-EncodedCommand` (UTF-16LE) — apostrofy, cudzysłówki
  i polskie znaki przestały psuć polecenia,
- `-NoProfile -NonInteractive -NoLogo` — start PowerShell skrócony kilkukrotnie,
- filtrowanie szumu `#< CLIXML` ze strumienia błędów — bez tego każde wywołanie
  wyglądało na nieudane, bo PowerShell 5.1 wrzuca tam rekordy postępu,
- kody wyjścia interpretowane świadomie: `sc stop` zwracające 1062 („usługa już
  zatrzymana”) i `taskkill` zwracające 128 („procesu nie było”) nie są błędami.

#### Rozpoznawanie wersji Windows

Wersja 1.x nie sprawdzała wersji systemu wcale, więc opcje dostępne tylko na
Windows 11 nie były filtrowane. Obecnie wersja czytana jest z rejestru
(`CurrentBuildNumber`), a opcje wymagające builda 22000+ są ukrywane na
Windows 10. Pięć opcji jest oznaczonych jako wymagające Windows 11.

---

### Zmienione

#### Wycofywanie zmian

Wersja 1.x nie zapisywała niczego przed zmianą, więc „wyłączenie” opcji
przywracało **wartość domyślną Windows**, a nie to, co było ustawione wcześniej.
Jeśli użytkownik miał własny plan zasilania albo specyficzny DNS od operatora,
po wyłączeniu opcji te ustawienia były tracone.

Obecnie przed każdą zmianą zapisywana jest migawka wartości rejestru (typ
wartości włącznie) do `%APPDATA%\VLMN Project Sentinel\backup\<opcja>.json`,
a przycisk „Przywróć stan poprzedni” odtwarza dokładnie to, co było — łącznie
z usuwaniem wartości, których wcześniej nie istniały.

#### Weryfikacja każdej zmiany

Wersja 1.x traktowała kod wyjścia polecenia jako dowód sukcesu. Tymczasem
`PowerShell` zwraca 0 także wtedy, gdy polecenie w środku się wysypało, a
`reg add` może „udać się” i tak nic nie zmienić, gdy blokuje go zasada grupowa
albo Ochrona przed modyfikacją (Tamper Protection).

Obecnie po każdej zmianie stan jest odczytywany ponownie i porównywany
z oczekiwanym. Gdy system zgłasza sukces, ale stan się nie zmienił, aplikacja
mówi to wprost wraz z prawdopodobną przyczyną, zamiast pokazywać fałszywe
„gotowe”.

#### Dziennik i ustawienia

Wersja 1.x nie zapisywała niczego trwałego. Obecnie:

- historia zmian w `%APPDATA%\VLMN Project Sentinel\history.jsonl` (czas, opcja,
  kierunek, wynik, szczegół) — format JSONL, więc da się go przeglądać i
  przetwarzać bez aplikacji,
- ustawienia interfejsu (rozmiar okna, ostatnia zakładka, wybrany resolver,
  tryb szyfrowania, preferencje potwierdzeń) w `settings.json`, zapis atomowy
  przez plik tymczasowy + `os.replace`,
- napotkanie uszkodzonego pliku ustawień przywraca wartości domyślne zamiast
  wywracać aplikację.

#### Wydajność odczytu stanu

Wersja 1.x przy **każdym** odświeżeniu stanu uruchamiała 14 procesów
zewnętrznych: siedem `powershell.exe` (Defender i cztery reguły ASR w pętli) oraz
siedem wywołań `netsh`, `sc query`, `fsutil`, `powercfg` i `schtasks`. Żadne
z nich nie było buforowane, więc przełączenie zakładki kosztowało tyle samo co
pierwszy odczyt. Obecnie stan jest czytany partiami, z buforowaniem na poziomie
modułów:

| Źródło | 1.x | 2.0 |
|---|---|---|
| Defender + reguły ASR | 7 procesów (3 Defender + 4 reguły ASR) | **1** na 19 reguł + Defender (bufor 60 s) |
| Zapora (grupy reguł) | — (brak takich opcji) | **1** na cztery grupy reguł |
| Usługi systemowe | `sc query` per usługa | **1** na wszystkie sondy |
| Zadania harmonogramu | `schtasks` per zadanie | **1** na wszystkie sondy |
| Karty sieciowe i DNS | `netsh` na każde odświeżenie | **1** (bufor 45 s) |

Odczyt 101 przełączalnych opcji trwa ~25 s i działa w tle — interfejs pozostaje
responsywny przez cały czas.

#### Czyszczenie przy starcie

Wersja 1.x tworzyła `vlmn_cleanup.bat` w `%TEMP%` i podpinała go pod
`schtasks /sc onstart`. Ścieżka w `%TEMP%` może zniknąć (czyszczenie dysku, inny
profil), więc zadanie zaczynało kończyć się błędem. Skrypt wykonywał też
`rd /s /q "%temp%\*"`, co potrafi usuwać pliki aktualnie używanych aplikacji.

Obecnie skrypt mieszka w `%ProgramData%\VLMN Project Sentinel`, usuwa wyłącznie
pliki starsze niż 30 minut (pomija zajęte), loguje swoje działanie i ma
opóźnienie startu, żeby nie konkurować z ładowaniem systemu.

---

### Dodane

#### Zakładki

`Project Sentinel` · `Pulpit` · `Prywatność` · `Bezpieczeństwo` · `Sieć i DNS` ·
`Wydajność` · `Gry` · `Wygląd i Eksplorator` · `Aplikacje i usługi`

Pierwsza zakładka, **Project Sentinel**, to konfigurator z wbudowanym
instalatorem. Po lewej wybiera się decyzje (Defender, UAC, Edge, drukowanie,
porządki systemowe, aplikacje AI), po prawej znajduje się panel **INSTALACJA**:
ocena optymalizacji 0–100, liczba etapów i akcji, lista zmian ryzykownych oraz
przycisk „Zainstaluj teraz”. Playbook jest dołączony do aplikacji
(`assets/playbook`) i wykonywany bezpośrednio — bez eksportu i bez kreatora AME.
Przed instalacją pojawia się okno ostrzegawcze z dokładną listą zmian.

**Diagnostyka nie jest osobną zakładką** — jej elementy są na Pulpicie:
dwie kolumny problemów („Do naprawy” i „Uwagi i stan”), przycisk pełnej analizy
pod nimi, tryb audytu ASR i eksport raportu. Dzięki temu najważniejsze
informacje są widoczne od razu po uruchomieniu.

Wersja 1.x miała trzy: `Pulpit`, `Bezpieczeństwo`, `Optymalizacja`.

#### Rozkład opcji

Wersja 1.x miała **trzy** zakładki i 21 przełączników opcji (plus 2 przełączniki
na Pulpicie, z których jeden nie działał). Kategorie `Prywatność`, `Sieć i DNS`,
`Gry`, `Wygląd i Eksplorator` oraz `Aplikacje i usługi` nie istniały —
opcje prywatności były wymieszane z bezpieczeństwem, a sieciowe
z optymalizacją. Diagnostyka jest teraz częścią Pulpitu.

| Zakładka 2.0 | Odpowiednik w 1.x | 1.x | 2.0 |
|---|---|---|---|
| Pulpit | Pulpit | 2 przełączniki (jeden martwy) | metryki, presety, 15 paneli, konserwacja |
| Prywatność | brak (opcje w Bezpieczeństwie) | — | **10** |
| Bezpieczeństwo | Bezpieczeństwo | 14 | **39** |
| Sieć i DNS | brak (1 opcja w Bezpieczeństwie) | — | **13** |
| Wydajność | Optymalizacja | 7 | **18** |
| Gry | brak | — | **6** |
| Wygląd i Eksplorator | brak | — | **12** |
| Aplikacje i usługi | brak | — | **11** |
| **Razem** | | **21 opcji, 3 zakładki, 8 grup** | **109 opcji, 9 zakładek, 41 grup** |

#### Prywatność (nowe)

Identyfikator reklamowy, historia aktywności, lokalizacja dla aplikacji,
wyszukiwanie w sieci z paska zadań (Bing), sugestie i reklamy w systemie,
Windows Spotlight na ekranie blokady, raportowanie błędów (WER), udostępnianie
danych diagnostycznych przez aplikacje, nagłówek `Accept-Language`.

#### Bezpieczeństwo (nowe)

- **19 reguł ASR** zamiast 4, pogrupowanych tematycznie: poczta i pliki, ochrona
  przed ransomware, skrypty, kontrola uruchamiania, poświadczenia i procesy,
  trwałość i urządzenia, aplikacje firm trzecich. Wśród reguł dotąd nieobecnych:
  blokada restartu do trybu awaryjnego, nadużyć podpisanych sterowników (BYOVD),
  procesów z PsExec/WMI, trwałości przez subskrypcje zdarzeń WMI, niezaufanych
  procesów z USB, webshelli na serwerach i procesów potomnych Adobe Readera.
- **Tryb audytu** dla wszystkich reguł ASR jednym kliknięciem — loguje zdarzenia
  bez blokowania, więc da się sprawdzić wpływ reguł zanim włączy się blokowanie.
- LSASS jako proces chroniony (`RunAsPPL`), blokada hashy LM, wymuszenie NTLMv2,
  WDigest bez haseł w pamięci, monit UAC na bezpiecznym pulpicie.
- Kontrolowany dostęp do folderów, sprawdzanie plików pobranych z sieci (IOAV),
  skanowanie archiwów, skryptów, nośników wymiennych i poczty.
- Wyłączenie SMBv1 (EternalBlue/WannaCry), LLMNR i NetBIOS (Responder),
  udostępniania połączenia internetowego (ICS), autoodtwarzania nośników.
- Wymaganie logowania po wybudzeniu.

#### Sieć i DNS (nowe)

- **Panel DNS**: wybór resolvera z ośmiu, tryb transportu (DoH / DoT / zwykły),
  przełącznik IPv6, przełącznik walidacji, lista kart docelowych i pominiętych,
  przycisk testu resolvera przed zmianą.
- **Ośmiu providerów**: AdGuard Standard / Family Protection / Non-filtering,
  Cloudflare w trzech wariantach (podstawowy, blokada malware, malware + treści
  dorosłe), Quad9, Google Public DNS. Adresy zgodne z dokumentacją AdGuard DNS.
- Wykrywanie aktywnego resolvera po **primary resolverze** karty (pierwszy adres,
  który Windows pyta w pierwszej kolejności), a nie po sprawdzeniu obecności
  wszystkich adresów — poprzednie podejście nie rozpoznawało konfiguracji
  częściowej ani mieszanej.
- Zapora: stan profili, grupy reguł identyfikowane niezależnym od języka
  identyfikatorem zasobu (`@FirewallAPI.dll,-32752` zamiast tłumaczonej nazwy
  „Odnajdowanie sieci”), blokada udostępniania plików, reguł Zdalnego pulpitu
  i Pomocy zdalnej.
- Strojenie TCP (auto-tuning, ECN, RSS, RSC), skrócenie czasów oczekiwania
  klienta DNS, wyłączenie sondowania NCSI.

#### Wydajność (nowe)

Plan najwyższej wydajności (poprawnie), minimalny stan procesora, brak usypiania
na zasilaniu sieciowym, wyłączenie szybkiego uruchamiania i hibernacji,
sprzętowe planowanie GPU, wyłączenie łagodzeń Spectre/Meltdown, priorytet dla
multimediów (`SystemResponsiveness`), znaczniki ostatniego dostępu NTFS, nazwy
8.3, długie ścieżki, czujnik pamięci (Storage Sense), wyłączenie SysMain
i Windows Search, czyszczenie plików tymczasowych, TRIM/defragmentacja,
odczyt stanu zdrowia dysków (SMART).

#### Gry (nowa zakładka)

Tryb gry, wyłączenie paska gry i nakładki Xbox, optymalizacje pełnego ekranu,
efekty wizualne ustawione na wydajność, wyłączenie usług Xbox Live, wyłączenie
zadań nagrywania w tle.

#### Wygląd i Eksplorator (nowa zakładka, w tym funkcje Windows 11)

Wyrównanie paska zadań do lewej, ukrycie przycisku Copilot, ukrycie widoku
zadań, ukrycie widżetów (zatrzymuje proces `msedgewebview2`), zmniejszenie pola
wyszukiwania, sekundy w zegarze, wszystkie ikony w obszarze powiadomień,
klasyczne menu kontekstowe, otwieranie Eksploratora na „Ten komputer”,
szczegółowe okno kopiowania plików, wyłączenie asystenta przyciągania okien,
wyłączenie animacji okien.

Pięć z tych opcji wymaga Windows 11 (build 22000+ / 22621+) i jest ukrywanych
na Windows 10.

#### Aplikacje i usługi (nowa zakładka)

Wyłączenie zadań telemetrycznych w harmonogramie, usługi pobranych map, bufora
wydruku (PrintNightmare), faksu, trybu pokazowego, powiadomień z poradami
Windows, działania aplikacji w tle; odraczanie automatycznych aktualizacji,
wyłączenie udostępniania aktualizacji P2P, usunięcie wstępnie zainstalowanych
aplikacji (lista jawna i ograniczona — Kalkulator, Zdjęcia, Notatnik i Sklep nie
są ruszane), wyłączenie autostartu OneDrive.

#### Diagnostyka na Pulpicie

Raport stanu systemu zbierany w tle: system, uprawnienia, czas pracy, pamięć,
dyski, Defender (ochrona, PUA, chmura, Tamper Protection, wiek definicji, liczba
reguł ASR, liczba wykluczeń), sieć i DNS, zapora, punkty przywracania, autostart.
Wynik jest przeliczany na ocenę 0–100 i na konkretne ustalenia z poziomem
powagi (`OK` / `INFO` / `UWAGA` / `PROBLEM`) oraz wskazaniem opcji, która dany
problem naprawia. Eksport do pliku tekstowego.

Diagnostyka **nie jest osobną zakładką** — jej elementy są częścią Pulpitu:

- dwie kolumny problemów obok siebie: **Do naprawy** (problemy i ostrzeżenia)
  oraz **Uwagi i stan** (informacje i pozycje już zabezpieczone),
- przycisk **Uruchom pełną diagnostykę** pod listami, z paskiem postępu,
- **Tryb audytu ASR** — loguje zdarzenia reguł bez blokowania,
- pełny raport tekstowy, domyślnie zwinięty, rozwijany przyciskiem,
- eksport raportu do pliku `.txt`.

Lista problemów jest wypełniana także przed pełnym raportem — opcjami, których
stanu nie udało się odczytać, żeby użytkownik od razu widział, co wymaga
uwagi.

#### Bezpieczeństwo operacji zbiorczych

- Zestaw „zalecany” obejmuje 56 bezpiecznych opcji i **pomija wszystkie
  oznaczone jako ryzykowne** — te trzeba włączyć świadomie, osobno.
- 26 opcji jest oznaczonych jako ryzykowne, każda z opisem skutków ubocznych.
- 7 opcji wymagających ponownego uruchomienia jest oznaczonych, a po ich
  zastosowaniu aplikacja przypomina o restarcie.
- Zapisywanie ustawień i dziennika jest atomowe (plik tymczasowy + `os.replace`).
- Pojedyncza instancja przez mutex — drugie uruchomienie nie nadpisuje stanu.
- Aplikacja **nie pozwala wyłączyć zapory** ani nie proponuje wyłączenia
  aktualizacji bezpieczeństwa.

#### Interfejs

- **Zero emoji.** Wersja 1.x miała je wszędzie: `🚀 Włącz wszystko (Zalecane)`,
  `🛡️ Windows Defender`, `⚙️ System`, `🔒 Prywatność & Bezpieczeństwo`,
  `✅ Wczytano ustawienia systemu`, `❌ Błąd harmonogramu`, `⏳ Sprawdzanie…`.
  Czternaście różnych znaków emoji w etykietach, przyciskach i dzienniku.
- **Zero HTML w etykietach.** Wersja 1.x budowała napisy znacznikami (6 otwierających
  znaczników, w tym 4 z atrybutem `style=` wpisanym wprost w string):
  `<h2>Witaj w VLMN Project Sentinel</h2>`,
  `<h3 style='color:#e57373'>🔒 Prywatność & Bezpieczeństwo</h3>`,
  `<hr style='background-color: #333; height: 1px; border: none;'>`,
  `<p style='color:#aaa'>Bezpieczne optymalizacje i prywatność.</p>`.
  Obecnie hierarchię buduje typografia: kolor, waga i rozstrzelenie liter.
- **Natywna ramka okna** zamiast własnego paska tytułu z imitacjami przycisków.
  Systemowe przyciski działają poprawnie: snap layouts na Windows 11, animacje,
  Aero Snap, przeciąganie bez przeliczania geometrii przy każdej klatce.
- **Brak dolnego paska stanu.** Wersja Windows i etykieta uprawnień były tam
  powielane. Postęp operacji pokazuje tytuł okna
  (`Wyłącz … (50%) — VLMN Project Sentinel 2.0.0`), szczegóły trafiają do
  dziennika.
- **Pasek boczny** zamiast zakładek `QTabWidget` — przy 9 kategoriach pasek
  zakładek przestałby się mieścić.
- **Gęsty układ narzędziowy**: lista wierszy (przełącznik + tytuł + identyfikator
  w kroju mono + stan) oraz inspektor szczegółów, zamiast dużych kolorowych kart.
- **Stan rzeczywisty, nie domyślny.** Każdy wiersz pokazuje `WŁĄCZONE` /
  `WYŁĄCZONE` / `NIEZNANE` odczytane z systemu, a nie założenie autora.
- **Oznaczenia `RYZYKO` i `RESTART`** przy opcjach, których to dotyczy.
- **Filtrowanie** opcji po nazwie, opisie, grupie i identyfikatorze, z licznikiem
  i możliwością ukrycia opcji ryzykownych.
- **Dostępność z klawiatury**: przełącznik ma `focusPolicy` i reaguje na
  Space/Enter, zmiana stanu następuje dopiero po zwolnieniu przycisku.
- Jeden kolor akcentu, cztery stany semantyczne, skala szarości — bez
  gradientów, cieni i przezroczystości.
- Ikona rysowana programowo i osadzana w nagłówku pliku wykonywalnego.

#### Język interfejsu

Język jest wykrywany z **języka interfejsu użytkownika Windows**
(`GetUserDefaultUILanguage`):

- interfejs polski → cała aplikacja po polsku,
- **każdy inny** język (angielski, niemiecki, ale też hiszpański czy japoński) →
  aplikacja przechodzi na angielski.

Wykrywanie opiera się na języku wyświetlania z *Ustawienia → Czas i język →
Język → Język interfejsu systemu Windows*, a nie na ustawieniach regionalnych.
Na maszynie, na której powstała ta wersja, `GetSystemDefaultUILanguage` zwraca
`en-US`, podczas gdy interfejs użytkownika jest polski (`pl-PL`) — i to interfejs
decyduje.

Tłumaczone jest wszystko, co widzi użytkownik: zakładki, 41 grup, 109 opcji wraz
z opisami i ostrzeżeniami o ryzyku, ośmiu providerów DNS, 19 reguł ASR, piętnaście
paneli systemowych, dziennik operacji, cały raport diagnostyczny, komunikaty
błędów i pomoc argumentów linii poleceń.

Do testów można wymusić język zmienną środowiskową:

```
set SENTINEL_LANG=en        # PowerShell: $env:SENTINEL_LANG = "en"
```

Pokrycie tłumaczeń pilnuje `tools\check_i18n.py` (448 komunikatów + 330 tekstów
danych, 0 braków) oraz test, który skanuje każde wywołanie `i18n.t()` w źródłach.
Brak wpisu w tabeli nigdy nie produkuje pustego napisu ani surowego klucza —
wyświetlany jest wtedy tekst źródłowy.

---

## Uruchamianie

### Instalacja

Repozytorium zawiera wyłącznie kod źródłowy — gotowy plik `.exe` nie jest
commitowany. Binaria są budowane przez GitHub Actions i publikowane jako
artefakt w zakładce **Actions** albo jako asset wydania.

```powershell
git clone https://github.com/vilementar/project-sentinel.git
cd project-sentinel
py -3.14 -m pip install -r requirements.txt
py -3.14 run.py
```

Wymagania: Windows 10/11, Python 3.14. Do samego uruchomienia wystarczy
PyQt6; PyInstaller i Pillow są potrzebne tylko do builda i generowania ikony.

### Gotowy plik wykonywalny

Po pobraniu wydania uruchom `VLMN.Project.Sentinel.exe`.

Build wydaniowy ma w manifeście `requireAdministrator`, więc przy uruchomieniu
pojawi się monit UAC. To zachowanie celowe: bez uprawnień administratora
większość zmian i tak nie zostałaby zapisana.

Wariant diagnostyczny (bez wymuszonego UAC, z konsolą) służy do sprawdzenia
działania bez wprowadzania zmian:

```
VLMN.Project.Sentinel-Debug.exe --report              # raport do pliku i koniec
VLMN.Project.Sentinel-Debug.exe --smoke-test           # weryfikacja builda
VLMN.Project.Sentinel-Debug.exe --no-elevate           # bez podnoszenia uprawnień
```

`--report` zbiera pełny raport stanu systemu i kończy działanie — przydatne, gdy
chcesz zobaczyć diagnostykę bez wchodzenia w interfejs. Raport trafia do
`%APPDATA%\VLMN Project Sentinel\sentinel-report.txt` albo do ścieżki podanej
w `--report-path`.

Aplikacja pilnuje pojedynczej instancji przez mutex — drugie uruchomienie kończy
się komunikatem zamiast drugiego okna.

### Kompilacja do .exe

```
py -3.14 tools\build.py                  # build wydaniowy
py -3.14 tools\build.py --debug          # wariant z konsolą, bez wymuszonego UAC
py -3.14 tools\build.py --debug --test   # build + smoke test spakowanego pliku
py -3.14 tools\build.py --icon           # przegeneruj assets\vlmn.ico
```

Skrypt sprawdza zależności przed kompilacją, a po niej weryfikuje wynik:
rozmiar, metadane wersji, poziom manifestu UAC i brak obcych bibliotek ICU.

Weryfikacja smoke-testu czyta **wartości po kolejności wierszy**, a nie etykiety,
bo etykiety są tłumaczone i zależą od języka systemu, na którym uruchomiono plik.

### Testy i narzędzia

```
py -3.14 -m pytest -q                    # 380 testów (~9 min z testami UI)
py -3.14 tools\check_i18n.py --strict    # audyt pokrycia tłumaczeń
py -3.14 tools\verify_layout.py          # przycinanie etykiet przy 6 rozmiarach okna
py -3.14 tools\cleanup.py                # sprzątanie artefaktów roboczych
```

`verify_layout.py` przechodzi przez wszystkie zakładki dla rozmiarów od 1440×900
do 900×620 i sprawdza trzy rzeczy: czy żadna etykieta nie jest przycięta, czy
żaden przycisk nie jest węższy niż jego tekst i czy żaden widget nie wystaje
poza okno. Testy UI działają także dla wymuszonego języka angielskiego, gdzie
teksty są dłuższe niż polskie.

---

## Bezpieczeństwo

- **Migawka przed zmianą.** Wartości rejestru (razem z typem) trafiają do
  `%APPDATA%\VLMN Project Sentinel\backup\`, więc „wyłącz” przywraca stan
  poprzedni, a nie domyślny Windows.
- **Manifest instalacji.** `install-state.json` zapisuje stan sprzed instalacji
  i wartości docelowe, więc aplikacja odróżnia „wgrana” od „przywrócona ręcznie”
  i pozwala cofnąć całą modyfikację bez zewnętrznego kreatora.
- **Katalog roboczy nie zostaje w systemie.** Skrypty instalatora są kopiowane
  do `%APPDATA%\VLMN Project Sentinel\staging` tylko na czas instalacji i usuwane
  po jej zakończeniu oraz przy zamykaniu aplikacji. Osierocone pliki
  `.settings-*.tmp` są sprzątane przy starcie.
- **Weryfikacja po zmianie.** Kod wyjścia nie jest dowodem sukcesu — stan jest
  odczytywany ponownie i porównywany z oczekiwanym.
- **Brak `shell=True`.** Wszystkie polecenia są listami argumentów, a PowerShell
  dostaje `-EncodedCommand` w UTF-16LE.
- **Żadnych cichych decyzji.** Opcje ryzykowne są oznaczone, opisane i pomijane
  przez preset „zalecany”; przed instalacją pojawia się pełna lista zmian.
- **Zasada minimalnego zakresu.** DNS zmienia się tylko na karcie z trasą
  domyślną, a reset dotyczy wyłącznie wskazanych interfejsów — nigdy `"*"`.
- Aplikacja nie oferuje wyłączenia zapory ani aktualizacji bezpieczeństwa.

Pełne zasady zgłaszania podatności: [`SECURITY.md`](SECURITY.md).

---

## Układ repozytorium

```
run.py                              uruchamianie ze źródeł
VLMN.Project.Sentinel.spec          spec PyInstaller (z komentarzem o UAC i ICU)
sentinel/
  app.py                            punkt wejścia, argumenty, pojedyncza instancja
  core/                             logika systemowa (bez zależności od Qt)
    installer.py                    model konfiguratora, rebrand, zgodność formatów
    native_install.py               plan wbudowanego instalatora (ocena, etapy)
    exec.py                         wykonywanie poleceń, -EncodedCommand, czyszczenie CLIXML
    registry.py                     dostęp do rejestru z weryfikacją zapisu
    system.py                       wersja Windows, uprawnienia, podnoszenie UAC
    dns.py                          resolvery, DoH/DoT, walidacja, rollback
    netinfo.py                      inwentaryzacja kart, filtr adapterów wirtualnych
    firewall.py                     zapora, grupy reguł niezależne od języka
    defender.py                     Defender, 19 reguł ASR
    power.py                        plany zasilania, limity procesora
    ntfs.py                         znaczniki ostatniego dostępu, nazwy 8.3
    actions.py                      typy akcji (rejestr, usługa, PowerShell, ASR, …)
    probes.py                       sondy stanu + bufory usług i zadań
    catalog.py                      109 opcji, 9 kategorii, preset, wyszukiwarka
    engine.py                       wykonanie zmian, weryfikacja, bufor stanów
    backup.py                       migawki stanu i przywracanie
    settings.py                     ustawienia i dziennik (zapis atomowy)
    shell_ops.py                    Eksplorator, czyszczenie, punkty, zadania, panele
    report.py                       raport diagnostyczny z oceną
  i18n/
    __init__.py                     wykrywanie języka systemu, t(), plural()
    tables.py                       tabele EN: zakładki, grupy, komunikaty
    messages_en.py                  komunikaty core + nazwy ASR i paneli
    catalog_en.py                   tłumaczenia 109 opcji (tytuł, opis, ryzyko)
  ui/
    theme.py                        paleta, typografia, QSS
    widgets.py                      przełącznik, wskaźnik stanu, pomocnicze
    pages.py                        lista opcji, inspektor, dziennik
    panels.py                       Pulpit (z diagnostyką)
    network_page.py                 panel DNS + opcje sieciowe
    installer_page.py               zakładka konfiguratora instalatora
    workers.py                      wątki robocze z rejestrem referencji
    main_window.py                  okno główne
tools/
  build.py                          build do .exe + weryfikacja + smoke test
  make_icon.py                      generowanie assets\vlmn.ico
  check_i18n.py                     audyt pokrycia tłumaczeń
  verify_layout.py                  sprawdzanie przycinania etykiet
  cleanup.py                        sprzątanie artefaktów roboczych
tests/                              380 testów, w tym regresje wersji 1.x
assets/                             ikona, banner i metadane wersji
assets/playbook/                    dołączony playbook instalatora
docs/                               zrzuty ekranu do README
```

### Testy regresji

Część testów odtwarza konkretne błędy wersji 1.x i pilnuje, żeby nie wróciły:

| Test | Pilnuje |
|---|---|
| `test_asr_office_child_ma_poprawny_guid` | błędnego GUID reguły ASR |
| `test_adaptery_wirtualne_sa_wykluczane` | ustawiania DNS na Hyper-V / WSL / Bluetooth |
| `test_reset_do_dhcp_dotyczy_wylacznie_wskazanych_kart` | `netsh delete dns "*" all` |
| `test_brad_odpowiedzi_resolvera_blokuje_zmiane` | ustawiania DNS bez testu serwera |
| `test_awaria_po_zmianie_wycofuje_konfiguracje` | braku automatycznego rollbacku |
| `test_enable_ultimate_aktywuje_kopie_a_nie_szablon` | aktywowania GUID szablonu zamiast kopii |
| `test_disable_ultimate_usuwa_zbedne_kopie` | zostawiania kopii planów w systemie |
| `test_apply_option_wykrywa_brak_efektu` | traktowania kodu 0 jako dowodu sukcesu |
| `test_run_z_lista_argumentow_nie_uzywa_shell` | `shell=True` z konkatenacją |
| `test_clean_stderr_usuwa_rekordy_postepu` | szumu CLIXML interpretowanego jako błąd |
| `test_last_access_state_czyta_rejestr_a_nie_tekst` | `'1' in stdout` na wyjściu `fsutil` |
| `test_zapis_i_odczyt_ustawien` | `os.replace` na otwartym pliku tymczasowym |
| `test_toggle_reaguje_na_klawiature` | braku obsługi klawiatury w przełączniku |
| `test_okno_uzwa_natywnej_ramki` | powrotu do `FramelessWindowHint` |
| `test_ui_nie_zawiera_emoji` | powrotu emoji do etykiet |
| `test_zrodla_nie_buduja_html_w_etykietach` | powrotu `<h3 style=…>` |
| `test_wszystkie_msgid_z_kodu_maja_tlumaczenie` | nowego komunikatu bez tłumaczenia |
| `test_nazwy_grup_katalogu_maja_tlumaczenie_w_message_en` | rozjazdu `GROUP_EN` i `MESSAGE_EN` |

---

## Jak aplikacja decyduje o zmianie

Każda opcja przechodzi przez ten sam tor, niezależnie od tego, czy jest
pojedynczym przełącznikiem, czy częścią operacji zbiorczej:

1. **Migawka** — bieżące wartości rejestru (z typem) trafiają do kopii.
2. **Wykonanie** — akcje idą listą argumentów, każda z limitem czasu; błąd
   jednej nie przerywa pozostałych.
3. **Weryfikacja** — stan jest odczytywany ponownie i porównywany z oczekiwanym.
4. **Zapis** — wynik (sukces albo konkretna przyczyna) trafia do dziennika
   ekranowego i do pliku.

Dla DNS dochodzą dwa kroki: test resolvera **przed** zmianą i test **po** zmianie
z automatycznym wycofaniem, jeśli DNS przestał odpowiadać.

---

© 2026 Vilementar
