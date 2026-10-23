# Współpraca

Dziękuję za zainteresowanie Project Sentinel.

## Zgłaszanie błędów

Użyj szablonu issue i dołącz:

- wersję aplikacji (tytuł okna) oraz wynik `winver`,
- kroki odtworzenia i oczekiwany rezultat,
- fragment `%APPDATA%\VLMN Project Sentinel\history.jsonl`,
- zrzut ekranu, jeśli problem dotyczy interfejsu.

Nie publikuj kluczy, tokenów ani danych osobowych.

## Pull requesty

1. Utwórz branch od `main`, np. `fix/opis`.
2. Ogranicz zmianę do jednego problemu.
3. Dodaj lub zaktualizuj test w `tests/`.
4. Uruchom:

   ```powershell
   py -3.14 -m pytest -q
   py -3.14 tools\check_i18n.py --strict
   ```

5. W opisie PR napisz, co i dlaczego zostało zmienione.

## Styl kodu

- Python 3.14, czytelne typowanie.
- Brak `shell=True` i pustych `except:`.
- Teksty widoczne dla użytkownika przez `i18n.t()`.
- Każdy nowy komunikat wymaga wpisu w tabeli tłumaczeń.
- Zero emoji i HTML w etykietach interfejsu.

## Licencja

Wnosząc zmianę, zgadzasz się na jej udostępnienie na licencji MIT.
