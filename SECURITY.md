# Bezpieczeństwo

Project Sentinel modyfikuje ustawienia systemu Windows i wymaga uprawnień
administratora. Traktuj go jak każde narzędzie administracyjne.

## Zgłaszanie podatności

Nie otwieraj publicznego issue, jeśli problem pozwala na eskalację uprawnień,
uruchomienie dowolnego kodu albo trwałe uszkodzenie konfiguracji systemu.
Skontaktuj się z autorem przez profil GitHub i podaj:

- wersję aplikacji oraz Windows,
- opis warunków i skutków,
- minimalny scenariusz odtworzenia,
- propozycję poprawki, jeśli ją masz.

## Zasady projektowe

- Brak `shell=True` — polecenia są przekazywane jako listy argumentów.
- PowerShell przez `-EncodedCommand` w UTF-16LE.
- Migawka przed zmianą i weryfikacja po zmianie.
- DNS wyłącznie na wskazanych kartach, nigdy przez wildcard `"*"`.
- Aplikacja nie oferuje wyłączenia zapory ani aktualizacji bezpieczeństwa.
- Opcje ryzykowne są oznaczane i pomijane przez preset „zalecany”.
