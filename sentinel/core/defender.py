"""Windows Defender: stan, ustawienia i reguly Attack Surface Reduction.

Znaleziony blad w oryginale: regula ``asr_2`` (blokada tworzenia procesow
przez Office) miala GUID ``D4F940AB-401B-4EFC-AADC-3A22E3F7B9AA`` - poprawny
identyfikator to ``d4f940ab-401b-4efc-aadc-ad5f3c50688a``. Zle ostatnie pole
sprawialo, ze ``Add-MpPreference`` odrzucalo regule i nigdy nie byla
stosowana, a UI i tak pokazywalo ja jako dostepna.

Dodatkowo oryginal sprawdzal stan przez ``'2' in result.stdout`` - taki test
lapal sie takze na ``12``, ``20``, sygnatury wersji czy numery regul.
Tu wszystko jest parsowane jako JSON z konkretnych pol.
"""

from __future__ import annotations

import enum
import time
from dataclasses import dataclass, field

from .. import i18n
from . import exec as sx


class AsrAction(int, enum.Enum):
    """Tryb dzialania reguly ASR (zgodny z ``AttackSurfaceReductionRules_Actions``)."""

    DISABLED = 0
    AUDIT = 1
    BLOCK = 2

    @property
    def label(self) -> str:
        return i18n.t({0: "Wyłączona", 1: "Audyt (loguje, nie blokuje)", 2: "Blokowanie"}[self.value])


@dataclass(frozen=True)
class AsrRule:
    """Jedna regula Attack Surface Reduction."""

    key: str
    guid: str
    name: str
    description: str
    group: str
    default_block: bool = True
    risky: bool = False

    @property
    def guid_upper(self) -> str:
        return self.guid.upper()


# Identyfikatory zgodne z dokumentacja Microsoft (attack-surface-reduction-rules-reference).
ASR_RULES: tuple[AsrRule, ...] = (
    AsrRule(
        key="asr_email_exe",
        guid="be9ba2d9-53ea-4cdc-84e5-9b1eeee46550",
        name="Blokuj pliki wykonywalne z poczty i webmaila",
        description=(
            "Uniemożliwia uruchamianie .exe, .dll, .scr i skryptów pobranych przez klienta poczty "
            "lub webmail. Najczęstszy wektor dostarczenia ransomware."
        ),
        group="Poczta i pliki",
    ),
    AsrRule(
        key="asr_office_child",
        guid="d4f940ab-401b-4efc-aadc-ad5f3c50688a",
        name="Blokuj tworzenie procesów potomnych przez Office",
        description=(
            "Zabrania Wordowi, Excelowi, PowerPointowi i Outlookowi uruchamiać inne programy. "
            "Blokuje makra tworzące cmd.exe, powershell.exe czy rundll32.exe."
        ),
        group="Poczta i pliki",
    ),
    AsrRule(
        key="asr_office_exe_content",
        guid="3b576869-a4ec-4529-8536-b80a7769e899",
        name="Blokuj tworzenie plików wykonywalnych przez Office",
        description="Zabrania aplikacjom Office zapisywać na dysk plików .exe, .dll i skryptów.",
        group="Poczta i pliki",
    ),
    AsrRule(
        key="asr_office_inject",
        guid="75668c1f-73b5-4cf0-bb93-3ecf5cb7cc84",
        name="Blokuj wstrzykiwanie kodu przez Office",
        description="Zabrania aplikacjom Office wstrzykiwać kod do innych procesów.",
        group="Poczta i pliki",
    ),
    AsrRule(
        key="asr_office_macro_win32",
        guid="92e97fa1-2edf-4476-bdd6-9dd0b4dddc7b",
        name="Blokuj wywołania Win32 API z makr Office",
        description="Odcina makrom VBA dostęp do API Win32 używanego do pobierania payloadu.",
        group="Poczta i pliki",
    ),
    AsrRule(
        key="asr_office_comm_child",
        guid="26190899-1602-49e8-8b27-eb1d0a1ce869",
        name="Blokuj tworzenie procesów przez aplikacje komunikacyjne Office",
        description="Dotyczy Outlooka i Teams - blokuje uruchamianie procesów potomnych.",
        group="Poczta i pliki",
    ),
    AsrRule(
        key="asr_ransomware",
        guid="c1db55ab-c21a-4637-bb3f-a12568109d35",
        name="Zaawansowana ochrona przed ransomware",
        description=(
            "Blokuje nieznane pliki wykonywalne i procesy uruchamiające się z katalogów "
            "podejrzanych o dystrybucję ransomware. Wymaga włączonej ochrony chmurowej."
        ),
        group="Ochrona przed ransomware",
        risky=True,
    ),
    AsrRule(
        key="asr_obfuscated",
        guid="5beb7efe-fd9a-4556-801d-275e5ffc04cc",
        name="Blokuj zaciemnione skrypty",
        description=(
            "Wykrywa skrypty PowerShell, JavaScript i VBScript z cechami zaciemniania "
            "(kodowanie base64, dynamiczne Invoke-Expression, upakowany kod)."
        ),
        group="Skrypty",
        risky=True,
    ),
    AsrRule(
        key="asr_js_vbs_exe",
        guid="d3e037e1-3eb8-44c8-a917-57927947596d",
        name="Blokuj pobrane pliki uruchamiane przez JS/VBS",
        description="Zabrania skryptom JS i VBScript uruchamiać pobrane pliki wykonywalne.",
        group="Skrypty",
    ),
    AsrRule(
        key="asr_prevalence",
        guid="01443614-cd74-433a-b99e-2ecdc07bfc25",
        name="Blokuj rzadko występujące pliki wykonywalne",
        description=(
            "Blokuje .exe/.dll/.scr, które nie są popularne w ekosystemie Microsoft, są bardzo nowe "
            "albo nie figurują na zaufanej liście. Skuteczne, ale może dawać fałszywe alarmy "
            "przy niszowym oprogramowaniu - warto najpierw włączyć tryb Audyt."
        ),
        group="Kontrola uruchamiania",
        risky=True,
    ),
    AsrRule(
        key="asr_lsass",
        guid="9e6c4e1f-7d60-472f-ba1a-a39ef669e4b2",
        name="Blokuj kradzież poświadczeń z LSASS",
        description=(
            "Zapobiega otwieraniu procesu lsass.exe przez inne programy - blokuje zrzucanie haseł "
            "i hashy NTLM narzędziami typu Mimikatz."
        ),
        group="Poświadczenia i procesy",
        risky=True,
    ),
    AsrRule(
        key="asr_copied_tools",
        guid="c0033c00-d16d-4114-a5a0-dc9b3a7d2ceb",
        name="Blokuj skopiowane lub podszywające się narzędzia systemowe",
        description=(
            "Wykrywa pliki podszywające się pod narzędzia systemowe (PsExec, WMIC) uruchamiane "
            "z nietypowych lokalizacji."
        ),
        group="Poświadczenia i procesy",
        risky=True,
    ),
    AsrRule(
        key="asr_psexec_wmi",
        guid="d1e49aac-8f56-4280-b9ba-993a6d77406c",
        name="Blokuj procesy z PsExec i WMI",
        description=(
            "Blok zdalny przez PsExec/WMI to typowa technika lateral movement. "
            "Nie włączaj, jeśli używasz narzędzi do zdalnego zarządzania."
        ),
        group="Poświadczenia i procesy",
        risky=True,
    ),
    AsrRule(
        key="asr_wmi_persistence",
        guid="e6db77e5-3df2-4cf1-b95a-636979351e5b",
        name="Blokuj trwałość przez subskrypcje zdarzeń WMI",
        description="Uniemożliwia malware utrwalenie się przez filtry i konsumenty zdarzeń WMI.",
        group="Trwałość i urządzenia",
    ),
    AsrRule(
        key="asr_usb",
        guid="b2b3f03d-6a65-4f7b-a9c7-1c7ef74a9ba4",
        name="Blokuj niezaufane procesy z USB",
        description="Zabrania uruchamiania niepodpisanych plików z pendrive'ów i dysków zewnętrznych.",
        group="Trwałość i urządzenia",
        risky=True,
    ),
    AsrRule(
        key="asr_signed_driver",
        guid="56a863a9-875e-4185-98a7-b882c64b5ce5",
        name="Blokuj nadużycia podatnych, podpisanych sterowników",
        description=(
            "Chroni przed techniką BYOVD - ładowaniem legalnie podpisanych, ale podatnych "
            "sterowników w celu wyłączenia zabezpieczeń. Może wymagać listy wykluczeń "
            "przy starszym sprzęcie."
        ),
        group="Trwałość i urządzenia",
        risky=True,
    ),
    AsrRule(
        key="asr_safe_mode",
        guid="33ddedf1-c6e0-47cb-833e-de6133960387",
        name="Blokuj restart do trybu awaryjnego",
        description=(
            "Zapobiega wymuszaniu trybu awaryjnego, w którym Defender jest wyłączony - "
            "technika używana do usunięcia ochrony przed zaszyfrowaniem plików."
        ),
        group="Trwałość i urządzenia",
    ),
    AsrRule(
        key="asr_adobe_child",
        guid="7674ba52-37eb-4a4f-a9a1-f0f9a1619a2c",
        name="Blokuj tworzenie procesów potomnych przez Adobe Reader",
        description="Zabrania Adobe Readerowi uruchamiać inne programy - wektor przez złośliwe PDF.",
        group="Aplikacje firm trzecich",
    ),
    AsrRule(
        key="asr_webshell",
        guid="a8f5898e-1dc8-49a9-9878-85004b8a61e6",
        name="Blokuj tworzenie webshelli na serwerach",
        description="Dotyczy serwerów WWW (IIS) - blokuje zapisywanie webshelli przez proces serwera.",
        group="Aplikacje firm trzecich",
    ),
)

ASR_BY_KEY: dict[str, AsrRule] = {r.key: r for r in ASR_RULES}
ASR_BY_GUID: dict[str, AsrRule] = {r.guid.lower(): r for r in ASR_RULES}
ASR_GROUPS: tuple[str, ...] = tuple(dict.fromkeys(r.group for r in ASR_RULES))

# Zestaw regul rekomendowanych do blokowania od razu (niskie ryzyko falszywych alarmow).
ASR_SAFE_KEYS: tuple[str, ...] = tuple(r.key for r in ASR_RULES if r.default_block and not r.risky)
ASR_ALL_KEYS: tuple[str, ...] = tuple(r.key for r in ASR_RULES)

# Przestarzale identyfikatory z oryginalnej aplikacji - sluza do migracji.
LEGACY_ASR_KEYS = ("asr_1", "asr_2", "asr_3", "asr_4")


@dataclass
class DefenderStatus:
    """Pelny stan Microsoft Defender Antivirus."""

    available: bool = True
    error: str = ""
    realtime: bool = False
    behavior_monitoring: bool = False
    pua: int = 0
    maps_reporting: int = 0
    sample_submission: int = 0
    block_at_first_seen: bool = False
    tamper_protected: bool = False
    controlled_folder_access: int = 0
    exclusions: int = 0
    signature_version: str = ""
    signature_age_days: int = 0
    engine_version: str = ""
    quick_scan_age: int | None = None
    full_scan_age: int | None = None
    asr: dict[str, AsrAction] = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    @property
    def pua_enabled(self) -> bool:
        return self.pua == 2

    @property
    def pua_audit(self) -> bool:
        return self.pua == 1

    @property
    def cloud_enabled(self) -> bool:
        # MAPSReporting: 0 wylaczone, 1 podstawowe, 2 zaawansowane.
        return self.maps_reporting in (1, 2) and not self.block_at_first_seen

    @property
    def cloud_advanced(self) -> bool:
        return self.maps_reporting == 2

    @property
    def signatures_fresh(self) -> bool:
        return self.signature_age_days >= 0 and self.signature_age_days <= 7

    def asr_action(self, key: str) -> AsrAction:
        return self.asr.get(key, AsrAction.DISABLED)


_STATUS_SCRIPT = r'''
$ErrorActionPreference = 'SilentlyContinue'
$p = Get-MpPreference
$s = Get-MpComputerStatus
if (-not $p -and -not $s) { 'NO_DEFENDER'; exit }
$ids = @()
$acts = @()
foreach ($i in $p.AttackSurfaceReductionRules_Ids) { if ($i) { $ids += $i.ToString().ToLowerInvariant() } }
foreach ($a in $p.AttackSurfaceReductionRules_Actions) { if ($null -ne $a) { $acts += [int]$a } }
$out = [ordered]@{
    realtime              = [bool]$s.RealTimeProtectionEnabled
    behavior_monitoring   = -not [bool]$p.DisableBehaviorMonitoring
    pua                   = if ($null -ne $p.PUAProtection) { [int]$p.PUAProtection } else { 0 }
    maps_reporting        = if ($null -ne $p.MAPSReporting) { [int]$p.MAPSReporting } else { 0 }
    sample_submission     = if ($null -ne $p.SubmitSamplesConsent) { [int]$p.SubmitSamplesConsent } else { 0 }
    block_at_first_seen   = [bool]$p.DisableBlockAtFirstSeen
    tamper_protected      = [bool]$s.IsTamperProtected
    controlled_folder_access = if ($null -ne $p.EnableControlledFolderAccess) { [int]$p.EnableControlledFolderAccess } else { 0 }
    exclusions            = @($p.ExclusionPath).Count + @($p.ExclusionProcess).Count + @($p.ExclusionExtension).Count
    signature_version     = "$($s.AntivirusSignatureVersion)"
    signature_age_days    = if ($null -ne $s.AntivirusSignatureAge) { [int]$s.AntivirusSignatureAge } else { -1 }
    engine_version        = "$($s.AMEngineVersion)"
    quick_scan_age        = if ($null -ne $s.QuickScanAge) { [int]$s.QuickScanAge } else { $null }
    full_scan_age         = if ($null -ne $s.FullScanAge) { [int]$s.FullScanAge } else { $null }
    asr_ids               = $ids
    asr_actions           = $acts
}
$out | ConvertTo-Json -Depth 4
'''


_STATUS_CACHE: "DefenderStatus | None" = None
_STATUS_AT = 0.0
CACHE_TTL = 60.0


def invalidate_cache() -> None:
    """Wymusza ponowny odczyt stanu Defendera (po zmianie ustawien/ASR)."""

    global _STATUS_CACHE, _STATUS_AT
    _STATUS_CACHE = None
    _STATUS_AT = 0.0


def status(*, refresh: bool = False) -> DefenderStatus:
    """Odczytuje stan Defendera, buforujac wynik na ``CACHE_TTL`` sekund.

    Bufor jest kluczowy dla wydajnosci: katalog ma 24 sondy (Defender + ASR)
    i bez bufora kazda z nich uruchamiala osobny proces PowerShell (~2 s),
    co dawalo prawie minute samego odczytu stanu przy starcie UI.
    """

    global _STATUS_CACHE, _STATUS_AT
    now = time.monotonic()
    if not refresh and _STATUS_CACHE is not None and (now - _STATUS_AT) < CACHE_TTL:
        return _STATUS_CACHE
    result_status = _read_status()
    _STATUS_CACHE, _STATUS_AT = result_status, now
    return result_status


def _read_status() -> DefenderStatus:
    """Faktyczny odczyt przez PowerShell (bez bufora)."""

    data, result = sx.run_ps_json(_STATUS_SCRIPT, timeout=120, label="stan Defender")
    if isinstance(data, str) and data.strip().upper().startswith("NO_DEFENDER"):
        return DefenderStatus(available=False, error=i18n.t("Microsoft Defender Antivirus jest niedostępny"))
    if not isinstance(data, dict):
        return DefenderStatus(
            available=False,
            error=result.message if result else i18n.t("brak odpowiedzi"),
        )

    ids = _as_str_list(data.get("asr_ids"))
    actions = _as_int_list(data.get("asr_actions"))
    asr: dict[str, AsrAction] = {}
    for position, guid in enumerate(ids):
        action = actions[position] if position < len(actions) else 0
        try:
            enum_action = AsrAction(action)
        except ValueError:
            enum_action = AsrAction.DISABLED
        rule = ASR_BY_GUID.get(guid)
        if rule is None:
            # Regula spoza naszej listy (np. ustawiona przez organizacje) - zapamietujemy
            # ja pod kluczem GUID, zeby nie zgubic stanu przy przywracaniu.
            asr[guid] = enum_action
            continue
        asr[rule.key] = enum_action

    return DefenderStatus(
        available=True,
        realtime=bool(data.get("realtime")),
        behavior_monitoring=bool(data.get("behavior_monitoring")),
        pua=int(data.get("pua") or 0),
        maps_reporting=int(data.get("maps_reporting") or 0),
        sample_submission=int(data.get("sample_submission") or 0),
        block_at_first_seen=bool(data.get("block_at_first_seen")),
        tamper_protected=bool(data.get("tamper_protected")),
        controlled_folder_access=int(data.get("controlled_folder_access") or 0),
        exclusions=int(data.get("exclusions") or 0),
        signature_version=str(data.get("signature_version") or ""),
        signature_age_days=int(data.get("signature_age_days", -1) or -1),
        engine_version=str(data.get("engine_version") or ""),
        quick_scan_age=_optional_int(data.get("quick_scan_age")),
        full_scan_age=_optional_int(data.get("full_scan_age")),
        asr=asr,
        raw=data,
    )


def _as_str_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text.lower()] if text else []
    if isinstance(value, (list, tuple)):
        return [str(v).strip().lower() for v in value if v and str(v).strip()]
    return []


def _as_int_list(value: object) -> list[int]:
    if value is None:
        return []
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [int(value)]
    if isinstance(value, str):
        text = value.strip()
        return [int(text)] if text.isdigit() else []
    if isinstance(value, (list, tuple)):
        out: list[int] = []
        for item in value:
            try:
                out.append(int(item))
            except (TypeError, ValueError):
                out.append(0)
        return out
    return []


def _optional_int(value: object) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _asr_script(pairs: Sequence[tuple[str, AsrAction]], *, remove: bool = False) -> str:
    """Buduje skrypt ustawiający reguły ASR.

    PowerShell przyjmuje **nazwy enumeracji** ``Disabled`` / ``AuditMode`` /
    ``Enabled``, a nie ``BLOCK``. Wcześniejsza wersja wysyłała ``BLOCK``,
    więc ``Add-MpPreference`` kończyło się błędem konwersji i **żadna** reguła
    nie była stosowana.
    """

    mode = {
        AsrAction.DISABLED: "Disabled",
        AsrAction.AUDIT: "AuditMode",
        AsrAction.BLOCK: "Enabled",
    }
    lines = ["$ErrorActionPreference='Stop'"]
    for guid, action in pairs:
        if remove or action is AsrAction.DISABLED:
            lines.append(f"Remove-MpPreference -AttackSurfaceReductionRules_Ids '{guid}'")
        else:
            lines.append(
                f"Add-MpPreference -AttackSurfaceReductionRules_Ids '{guid}' "
                f"-AttackSurfaceReductionRules_Actions {mode[action]}"
            )
    lines.append("'DONE'")
    return "\n".join(lines)


def set_asr_rule(key: str, action: AsrAction) -> sx.Result:
    """Ustawia pojedyncza regule ASR i weryfikuje rezultat odczytem zwrotnym."""

    rule = ASR_BY_KEY.get(key)
    if rule is None:
        return sx.Result(False, key, error=i18n.t("nieznana reguła ASR: {key}", key=key))
    return set_asr_rules([(key, action)])


def set_asr_rules(pairs: Sequence[tuple[str, AsrAction]]) -> sx.Result:
    """Ustawia wiele regul ASR jednym wywolaniem (duzo szybciej niz po jednej)."""

    resolved: list[tuple[str, AsrAction]] = []
    for key, action in pairs:
        rule = ASR_BY_KEY.get(key)
        if rule is None:
            continue
        resolved.append((rule.guid, action))
    if not resolved:
        return sx.Result(False, "asr", error=i18n.t("brak poprawnych reguł do ustawienia"))

    script = _asr_script(resolved)
    applied = sx.run_ps(script, timeout=180, label="ustawianie reguł ASR")
    if not applied.ok:
        message = applied.message
        if "tamper" in message.lower() or "0x8007" in message:
            message += " " + i18n.t(
                "prawdopodobnie blokuje to Ochrona przed modyfikacją (Tamper Protection). "
                "Wyłącz ją w: Bezpieczeństwo Windows, Ochrona przed wirusami, Zarządzanie ustawieniami."
            )
        return sx.Result(False, applied.command, returncode=applied.returncode, stderr=message)

    # Weryfikacja: PowerShell zwraca 0 takze przy cichym odrzuceniu zmiany,
    # wiec czytamy stan ponownie (refresh=True omija bufor).
    current = status(refresh=True)
    problems: list[str] = []
    for key, action in pairs:
        if key not in ASR_BY_KEY:
            continue
        actual = current.asr_action(key)
        if actual is not action:
            problems.append(i18n.t("{rule}: oczekiwano {expected}, jest {actual}", rule=i18n.t(ASR_BY_KEY[key].name), expected=action.label, actual=actual.label))
    if problems:
        hint = ""
        if current.tamper_protected:
            hint = " " + i18n.t(
                "Wykryto włączoną Ochronę przed modyfikacją (Tamper Protection) — to najczęstsza "
                "przyczyna. Wyłącz ją w aplikacji Bezpieczeństwo Windows."
            )
        return sx.Result(False, "asr", error="; ".join(problems) + hint)
    return sx.Result(True, "asr", returncode=0, stdout=i18n.t("Zaktualizowano {count} reguł ASR", count=len(pairs)))


def clear_all_asr() -> sx.Result:
    """Usuwa wszystkie reguly ASR ustawione przez aplikacje."""

    pairs = [(rule.guid, AsrAction.DISABLED) for rule in ASR_RULES]
    script = _asr_script(pairs, remove=True)
    result = sx.run_ps(script, timeout=180, label="usuwanie reguł ASR")
    invalidate_cache()
    return result


def set_preference(name: str, value: object) -> sx.Result:
    """Ustawia pojedyncza preferencje Defendera (``Set-MpPreference``)."""

    if isinstance(value, bool):
        literal = "$true" if value else "$false"
    elif isinstance(value, int):
        literal = str(value)
    elif isinstance(value, str) and value.startswith("$"):
        literal = value
    else:
        literal = f"'{str(value)}'"
    script = f"$ErrorActionPreference='Stop'\nSet-MpPreference -{name} {literal}\n'DONE'"
    result = sx.run_ps(script, timeout=120, label=f"Set-MpPreference -{name}")
    invalidate_cache()
    return result


def update_signatures() -> sx.Result:
    """Pobiera najnowsze definicje zagrozen."""

    script = "$ErrorActionPreference='Stop'\nUpdate-MpSignature -UpdateSource MicrosoftUpdateServer\n'DONE'"
    result = sx.run_ps(script, timeout=600, label="aktualizacja definicji")
    if result.ok:
        return result
    fallback = sx.run(
        [
            r"C:\Program Files\Windows Defender\MpCmdRun.exe",
            "-SignatureUpdate",
        ],
        timeout=600,
        label="MpCmdRun -SignatureUpdate",
    )
    return fallback if fallback.ok else result


def quick_scan() -> sx.Result:
    script = "$ErrorActionPreference='Stop'\nStart-MpScan -ScanType QuickScan -AsJob | Out-Null\n'STARTED'"
    return sx.run_ps(script, timeout=120, label="szybkie skanowanie")


def full_scan() -> sx.Result:
    script = "$ErrorActionPreference='Stop'\nStart-MpScan -ScanType FullScan -AsJob | Out-Null\n'STARTED'"
    return sx.run_ps(script, timeout=120, label="pełne skanowanie")


def open_security_center() -> sx.Result:
    """Otwiera aplikacje Bezpieczenstwo Windows na stronie antywirusa."""

    from . import system

    return system.open_path("windowsdefender://threatsettings")
