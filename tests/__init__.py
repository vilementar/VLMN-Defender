r"""Pakiet testow VLMN Project Sentinel.

Testy sa podzielone na dwie grupy:

* **jednostkowe** - logika czysta (katalog, sondy, DNS, powercfg), bez dotykania
  systemu. Uruchamiane zawsze.
* **integracyjne** - wywolania PowerShell/CIM na prawdziwym systemie. Oznaczane
  ``@pytest.mark.integration`` i pomijane domyslnie, bo trwaja minuty i
  wymagaja uprawnien.

Czesc testow wprost odtwarza bledy znalezione w zdekompilowanej wersji 1.x,
zeby udowodnic, ze zostaly naprawione.
"""