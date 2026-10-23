# Changelog

Wszystkie istotne zmiany w projekcie **VLMN Project Sentinel**.

Format oparty na [Keep a Changelog](https://keepachangelog.com/pl/1.1.0/),
wersjonowanie zgodne z [Semantic Versioning](https://semver.org/lang/pl/).

## [Unreleased]

### Added

- **Wykrywanie stanu modyfikacji.** Moduł `sentinel/core/install_state.py`
  zapisuje manifest `install-state.json` (schema v2) z migawką sprzed instalacji
  oraz wartościami docelowymi. Cztery statusy: `NOT_INSTALLED`, `APPLIED`,
  `PARTIAL` i `REVERTED`.
- **Panel `STAN MODYFIKACJI`** w konfiguratorze. Pokazuje, czy modyfikacja jest
  wgrana, częściowa, przerwana albo już przywrócona, wraz z liczbą akcji,
  czasem instalacji i ostrzeżeniem o zmianach nieodwracalnych.
- **Przycisk „Przywróć stan sprzed modyfikacji”.** Cofa wartości rejestru,
  klucze, całe drzewa kluczy, tryby usług i zadania harmonogramu zapisane przed
  instalacją. Wymaga uprawnień administratora i potwierdzenia w oknie dialogowym.
- **`RestoreWorker`** — przywracanie działa w wątku tła, raportuje postęp
  pięciu etapów i nie blokuje interfejsu.
- **Testy manifestu i przywracania** (`tests/test_install_state.py`, 31 testów):
  serializacja JSON, wykrywanie stanu, cofanie rejestru, usług i zadań,
  raportowanie błędów oraz powtórne przywracanie.
- **Sprzątanie katalogu roboczego** — testy pilnują, że staging jest budowany
  od zera i usuwany po instalacji oraz po zamknięciu aplikacji.

### Changed

- **Okno potwierdzenia instalacji** ma układ dwukolumnowy: po lewej stronie
  zwięzłe ostrzeżenia i liczniki (etapy, akcje, ryzykowne zmiany, restarty),
  po prawej lista etapów w przewijanym panelu o stałej wysokości. Wcześniej
  cała lista trafiała do `QMessageBox.setInformativeText`, przez co przy
  55 etapach okno rosło ponad wysokość ekranu i trzeba było przewijać samo
  okno. Domyślnym przyciskiem pozostaje „Anuluj”.
- **Baner w README** korzysta z `<picture>`: wariant ciemny i jasny wybierany
  przez `prefers-color-scheme`, z fallbackiem `<img width="900">` dla starszych
  rendererów. Oba pliki PNG są w repozytorium i nie podlegają ignorowaniu.
- README opisuje panel stanu modyfikacji i przywracanie; licznik testów
  zaktualizowany do 372 zaliczonych i 8 pominiętych (380 zebranych).
- Instalator zapisuje manifest **przed** wykonaniem akcji, więc przerwana
  instalacja nadal ma punkt odniesienia do przywrócenia.

### Fixed

- Opis stanu `REVERTED` pokazuje czas przywrócenia, a nie czas instalacji.
- `install_state.can_restore()` uwzględnia wyłącznie manifesty, które mają
  przynajmniej jeden wpis do cofnięcia.
- **Katalog roboczy instalatora** (`%APPDATA%\VLMN Project Sentinel\staging`)
  jest czyszczony przed każdą instalacją i po niej. Wcześniej pliki z poprzednich
  wersji zostawały w nim na stałe — w tym `Sentinel-Toolkit-Setup.exe` z czasów
  osobnego instalatora narzędzia.
- **Osierocone pliki `.settings-*.tmp`** po przerwaniu zapisu ustawień są
  usuwane przy starcie aplikacji.

### Removed

- **Sentinel Toolkit** — usunięty instalator `Sentinel-Toolkit-Setup.exe`,
  blok instalacyjny w `assets/playbook/Configuration/custom.yml`, stałe
  `TOOLKIT_*` oraz powiązane testy. Wszystkie funkcje przejął wbudowany
  instalator Project Sentinel.
- Zależność testów od pliku Toolkit — testy korzystają teraz z akcji playbooka
  (`XOS-DD.ps1`, `SCRIPT_DEFENDER_DISABLE`).

## [2.0] - 2026-10-22

Wydanie przełomowe: kod odtworzony z `VLMN.Project.Sentinel.exe` i przepisany
od podstaw jako nowa architektura z warstwą systemową oddzieloną od interfejsu.

### Added

- **9 zakładek i 109 opcji** (wersja 1.x miała 3 zakładki i 21 działających
  opcji) w 41 grupach: prywatność, bezpieczeństwo, sieć i DNS, wydajność, gry,
  wygląd i Eksplorator oraz aplikacje i usługi.
- **Wbudowany instalator** z panelem `INSTALACJA`: ocena optymalizacji 0–100,
  lista etapów, ostrzeżenia i podgląd zmian przed startem. Playbook jest
  dołączony do aplikacji i wykonywany bez kreatora AME.
- **19 reguł ASR** Defendera (wersja 1.x miała 4, jedna nigdy nie działała).
- **8 providerów DNS** z DoH/DoT, testem resolvera przed i po zmianie oraz
  automatycznym rollbackiem.
- **Diagnostyka na Pulpicie** — dwie kolumny problemów, raport z oceną 0–100,
  tryb audytu ASR i eksport do pliku.
- **Migawki stanu i przywracanie** dokładnych wartości rejestru, także
  usuwanie kluczy, których wcześniej nie było.
- **Interfejs polsko-angielski** z wykrywaniem języka systemu Windows.
- **Testy, CI i build** — regresje wersji 1.x, audyt tłumaczeń, weryfikacja
  układu etykiet oraz skrypt kompilacji do `.exe`.

### Changed

- Architektura warstwowa: `core/` bez zależności od Qt, `ui/` wyłącznie
  prezentacja, `tools/` poza pakietem aplikacji.
- Konfigurator pokazuje panel `INSTALACJA` zamiast eksportu playbooka;
  użytkownik nie wskazuje pliku playbooka w interfejsie.
- Wszystkie polecenia zewnętrzne są listami argumentów, bez `shell=True`;
  PowerShell dostaje `-EncodedCommand` w UTF-16LE.
- Podnoszenie uprawnień przez manifest UAC zamiast `ShellExecuteW` po
  utworzeniu `QApplication`.
- Własna ikona osadzona w PE, pełne metadane wersji `2.0.0.0` i natywna
  ramka okna.

### Fixed

- **AdGuard DNS — cztery niezależne przyczyny utraty internetu:** ustawianie
  DNS na kartach wirtualnych, czyszczenie DNS na wszystkich interfejsach przez
  wildcard `"*"`, nadpisywanie IPv4 przez IPv6 oraz brak testu resolvera przed
  zmianą.
- **Błędny GUID reguły ASR** pakietu Office — reguła nie była stosowana mimo
  włączonego przełącznika.
- **Usługi, reguły zapory i reguły ASR** nie były stosowane z powodu błędów
  składni wywołań; 17 akcji rejestru kończyło się `ValueError`.
- **Zapis ustawień** — `os.replace` wykonywany na otwartym pliku tymczasowym
  powodował utratę konfiguracji.
- **Punkt przywracania** — checkbox był tworzony, ale nie wywoływał żadnej
  akcji.
- **Wycieki uchwytów rejestru** i wątki nadpisywane przy szybkim przełączaniu.
- **Rozpoznawanie stanu na polskim Windows** — porównywanie tekstu zamiast
  wartości rejestru.
- **Plan zasilania „najwyższa wydajność”** — aktywowanie GUID szablonu zamiast
  kopii.

### Removed

- Zależność od kreatora AME i eksportu playbooka.
- Wszystkie wywołania `shell=True` (15 w wersji 1.x).
- Puste bloki `except:` (13 w wersji 1.x).
- Emoji i inline HTML w etykietach interfejsu.

## [1.0] - 2026-10-21

### Added

- Pierwsze publiczne wydanie: 3 zakładki, 21 działających opcji, polski
  interfejs i podstawowe przełączniki prywatności, bezpieczeństwa i wydajności.

[Unreleased]: https://github.com/vilementar/project-sentinel/compare/v2.0...HEAD
[2.0]: https://github.com/vilementar/project-sentinel/compare/v1.0...v2.0
[1.0]: https://github.com/vilementar/project-sentinel/releases/tag/v1.0
