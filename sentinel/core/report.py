"""Zbiorczy raport o stanie systemu dla zakladki Diagnostyka.

Oryginal mial tylko przelaczniki i log - nie bylo sposobu, zeby zobaczyc
calosciowy stan komputera. Ten modul zbiera wszystkie istotne wskazniki
w kilku wywolaniach (zamiast kilkudziesieciu) i zwraca strukture gotowa
do wyswietlenia oraz ocenia ja według prostych progow.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .. import i18n
from . import exec as sx

SEVERITY_OK = "ok"
SEVERITY_INFO = "info"
SEVERITY_WARN = "warn"
SEVERITY_BAD = "bad"


@dataclass
class Finding:
    """Pojedyncze spostrzezenie z raportu."""

    area: str
    title: str
    detail: str
    severity: str = SEVERITY_INFO
    option_id: str = ""


@dataclass
class SystemReport:
    """Pelny raport diagnostyczny."""

    os_label: str = ""
    uptime_minutes: int = 0
    admin: bool = False
    memory_total_gb: float = 0.0
    memory_used_percent: float = 0.0
    disks: list[dict[str, Any]] = field(default_factory=list)
    startup_items: list[dict[str, str]] = field(default_factory=list)
    services_running: int = 0
    processes: int = 0
    windows_update_pending: int = 0
    defender: dict[str, Any] = field(default_factory=dict)
    network: dict[str, Any] = field(default_factory=dict)
    firewall: dict[str, Any] = field(default_factory=dict)
    restore_points: list[dict[str, Any]] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    duration_seconds: float = 0.0

    @property
    def score(self) -> int:
        """Ocena 0-100 liczona na podstawie znalezionych problemow."""

        penalty = sum(
            {SEVERITY_BAD: 12, SEVERITY_WARN: 5, SEVERITY_INFO: 1, SEVERITY_OK: 0}.get(f.severity, 0)
            for f in self.findings
        )
        return max(0, min(100, 100 - penalty))

    @property
    def problems(self) -> list[Finding]:
        return [f for f in self.findings if f.severity in (SEVERITY_WARN, SEVERITY_BAD)]

    def uptime_text(self) -> str:
        """Czas pracy w postaci "{dni} {godziny} {minuty}".

        Uzywa odmiany liczebnikowej i tlumaczy kazda forme przez ``i18n.t()``.
        Wczesniejsza wersja miala sztywne "{days} dni" (bledne dla 1 i 2) oraz
        nie tlumaczyla form, wiec przy jezyku angielskim pokazywala polskie
        slowa.
        """

        total = int(self.uptime_minutes)
        days, rest = divmod(total, 1440)
        hours, minutes = divmod(rest, 60)

        parts: list[str] = []
        if days:
            parts.append(_plural(days, "{n} dzień", "{n} dni", "{n} dni"))
        if hours:
            parts.append(_plural(hours, "{n} godzina", "{n} godziny", "{n} godzin"))
        parts.append(_plural(minutes, "{n} minuta", "{n} minuty", "{n} minut"))
        return " ".join(parts)


def _plural(n: int, one: str, few: str, many: str) -> str:
    """Odmiana liczebnikowa z tlumaczeniem kazdej formy."""

    forms = {"one": i18n.t(one), "few": i18n.t(few), "many": i18n.t(many)}
    return i18n.plural(n, forms).replace("{n}", str(n))


_REPORT_SCRIPT = r'''
$ErrorActionPreference = 'SilentlyContinue'
$out = [ordered]@{}

$os = Get-CimInstance Win32_OperatingSystem
$out.uptime_minutes = [int](((Get-Date) - $os.LastBootUpTime).TotalMinutes)
$out.memory_total_gb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
$free = $os.FreePhysicalMemory / 1MB
$out.memory_used_percent = [math]::Round((1 - ($free / ($os.TotalVisibleMemorySize / 1MB))) * 100, 1)

$out.disks = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object {
    [pscustomobject]@{
        drive = $_.DeviceID
        label = $_.VolumeName
        size_gb = [math]::Round($_.Size / 1GB, 1)
        free_gb = [math]::Round($_.FreeSpace / 1GB, 1)
        free_percent = if ($_.Size -gt 0) { [math]::Round(($_.FreeSpace / $_.Size) * 100, 1) } else { 0 }
    }
})

$out.startup_items = @(Get-CimInstance Win32_StartupCommand | ForEach-Object {
    [pscustomobject]@{ name = $_.Name; command = $_.Command; location = $_.Location }
})

$out.services_running = @(Get-CimInstance Win32_Service -Filter "State='Running'").Count
$out.processes = @(Get-Process).Count

$out.top_processes = @(Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 8 | ForEach-Object {
    [pscustomobject]@{ name = $_.ProcessName; memory_mb = [math]::Round($_.WorkingSet64 / 1MB, 0) }
})

$out.update_pending = @(Get-HotFix | Where-Object { $_.InstalledOn -gt (Get-Date).AddDays(-90) }).Count
$out.last_hotfix = (Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 1).InstalledOn

$out | ConvertTo-Json -Depth 5
'''


def collect() -> SystemReport:
    """Zbiera raport. Kazda sekcja jest izolowana - awaria jednej nie psuje calosci."""

    import time

    from . import defender as defender_mod
    from . import dns as dns_mod
    from . import firewall as firewall_mod
    from . import shell_ops
    from . import system

    started = time.monotonic()
    report = SystemReport()

    try:
        info = system.windows_info()
        report.os_label = info.label
        report.admin = system.is_admin()
    except Exception:
        report.os_label = "nieznany system"

    data, _ = sx.run_ps_json(_REPORT_SCRIPT, timeout=240, label="raport systemowy")
    if isinstance(data, dict):
        report.uptime_minutes = _as_int(data.get("uptime_minutes"))
        report.memory_total_gb = _as_float(data.get("memory_total_gb"))
        report.memory_used_percent = _as_float(data.get("memory_used_percent"))
        report.disks = _as_dict_list(data.get("disks"))
        report.startup_items = _as_str_dict_list(data.get("startup_items"))
        report.services_running = _as_int(data.get("services_running"))
        report.processes = _as_int(data.get("processes"))
        report.windows_update_pending = _as_int(data.get("update_pending"))

    try:
        status = defender_mod.status()
        report.defender = {
            "available": status.available,
            "realtime": status.realtime,
            "pua": status.pua,
            "behavior": status.behavior_monitoring,
            "cloud": status.cloud_enabled,
            "tamper": status.tamper_protected,
            "signature_version": status.signature_version,
            "signature_age_days": status.signature_age_days,
            "quick_scan_age": status.quick_scan_age,
            "exclusions": status.exclusions,
            "asr_block_count": sum(1 for a in status.asr.values() if a is defender_mod.AsrAction.BLOCK),
            "asr_audit_count": sum(1 for a in status.asr.values() if a is defender_mod.AsrAction.AUDIT),
            "asr_total": len(defender_mod.ASR_RULES),
        }
    except Exception as exc:
        report.defender = {"available": False, "error": str(exc)}

    try:
        report.network = dns_mod.current_state()
    except Exception as exc:
        report.network = {"ok": False, "message": str(exc)}

    try:
        state = firewall_mod.state()
        report.firewall = {
            "available": state.available,
            "all_profiles_on": state.all_profiles_on,
            "profiles": {name: p.enabled for name, p in state.profiles.items()},
            "total_rules": state.total_rules,
            "discovery": state.network_discovery_rules_enabled,
            "sharing": state.file_sharing_rules_enabled,
            "rdp": state.remote_desktop_rules_enabled,
        }
    except Exception as exc:
        report.firewall = {"available": False, "error": str(exc)}

    try:
        points, _ = shell_ops.list_restore_points(limit=5)
        report.restore_points = [
            {"seq": p.sequence, "desc": p.description, "created": p.creation_time} for p in points
        ]
    except Exception:
        report.restore_points = []

    report.findings = _evaluate(report)
    report.duration_seconds = round(time.monotonic() - started, 2)
    return report


def _evaluate(report: SystemReport) -> list[Finding]:
    """Przelicza zebrane dane na konkretne, dzialajace wskazowki."""

    findings: list[Finding] = []

    if not report.admin:
        findings.append(
            Finding(
                i18n.t("System"),
                i18n.t("Brak uprawnień administratora"),
                i18n.t(
                    "Większość zmian wymaga podwyższonych uprawnień. "
                    "Uruchom aplikację ponownie jako administrator."
                ),
                SEVERITY_BAD,
            )
        )

    if report.uptime_minutes and report.uptime_minutes > 60 * 24 * 10:
        findings.append(
            Finding(
                i18n.t("System"),
                i18n.t("System działa ponad 10 dni bez restartu"),
                i18n.t(
                    "Czas pracy: {uptime}. Długi czas działania utrwala wycieki pamięci "
                    "i uniemożliwia zastosowanie części zmian. Zalecany pełny restart.",
                    uptime=report.uptime_text(),
                ),
                SEVERITY_WARN,
            )
        )

    if report.memory_used_percent >= 90:
        findings.append(
            Finding(
                i18n.t("Pamięć"),
                i18n.t("Bardzo wysokie użycie pamięci RAM"),
                i18n.t(
                    "{percent:.0f}% z {total:.1f} GB. System zacznie intensywnie stronicować na dysk.",
                    percent=report.memory_used_percent,
                    total=report.memory_total_gb,
                ),
                SEVERITY_WARN,
            )
        )

    for disk in report.disks:
        free_percent = _as_float(disk.get("free_percent"))
        free_gb = _as_float(disk.get("free_gb"))
        if free_percent and free_percent < 8:
            findings.append(
                Finding(
                    i18n.t("Dysk"),
                    i18n.t("Mało miejsca na dysku {drive}", drive=str(disk.get("drive", ""))),
                    i18n.t(
                        "Wolne: {free_gb:.1f} GB ({free_percent:.0f}%). Poniżej 10% Windows zwalnia, "
                        "a aktualizacje mogą się nie zainstalować.",
                        free_gb=free_gb,
                        free_percent=free_percent,
                    ),
                    SEVERITY_BAD if free_percent < 4 else SEVERITY_WARN,
                    "opt_cleanup_temp_now",
                )
            )

    defender = report.defender
    if defender:
        if not defender.get("available", False):
            findings.append(
                Finding(
                    i18n.t("Defender"),
                    i18n.t("Nie udało się odczytać stanu Microsoft Defender"),
                    i18n.t(defender.get("error") or "Brak odpowiedzi modułu Defender."),
                    SEVERITY_WARN,
                )
            )
        else:
            if not defender.get("realtime"):
                findings.append(
                    Finding(
                        i18n.t("Defender"),
                        i18n.t("Ochrona w czasie rzeczywistym jest wyłączona"),
                        i18n.t("To podstawowa warstwa antywirusowa. Włącz ją w zakładce Bezpieczeństwo."),
                        SEVERITY_BAD,
                        "defender_realtime",
                    )
                )
            if defender.get("pua", 0) != 2:
                findings.append(
                    Finding(
                        i18n.t("Defender"),
                        i18n.t("Blokowanie PUA nie jest aktywne"),
                        i18n.t(
                            "Potencjalnie niechciane aplikacje (adware, instalatory z dodatkami) "
                            "nie są blokowane."
                        ),
                        SEVERITY_WARN,
                        "defender_pua",
                    )
                )
            age = defender.get("signature_age_days", -1)
            if isinstance(age, int) and age >= 0 and age > 7:
                findings.append(
                    Finding(
                        i18n.t("Defender"),
                        i18n.t("Definicje zagrożeń są nieaktualne"),
                        i18n.t(
                            "Ostatnia aktualizacja: {age} dni temu. Zalecane poniżej 7 dni.", age=age
                        ),
                        SEVERITY_WARN,
                        "update_definitions",
                    )
                )
            asr_block = _as_int(defender.get("asr_block_count"))
            asr_total = _as_int(defender.get("asr_total"))
            if asr_total and asr_block < asr_total // 2:
                findings.append(
                    Finding(
                        i18n.t("Defender"),
                        i18n.t("Włączona tylko część reguł ASR"),
                        i18n.t(
                            "Aktywne w trybie blokowania: {block} z {total}. "
                            "Reguły ASR blokują najczęstsze techniki początkowe ataków.",
                            block=asr_block,
                            total=asr_total,
                        ),
                        SEVERITY_INFO,
                    )
                )
            if defender.get("exclusions", 0) > 3:
                findings.append(
                    Finding(
                        i18n.t("Defender"),
                        i18n.t("Duża liczba wykluczeń skanowania"),
                        i18n.t(
                            "Zdefiniowano {count} wykluczeń. Wykluczone ścieżki nie są skanowane — "
                            "sprawdź, czy nie zostały dodane przez malware.",
                            count=defender.get("exclusions"),
                        ),
                        SEVERITY_WARN,
                    )
                )

    network = report.network or {}
    if network:
        provider = network.get("provider_name", "")
        if provider and provider != "Automatyczny (DHCP / router)":
            severity = SEVERITY_OK
            detail = i18n.t("Aktywny resolver: {provider}.", provider=i18n.t(provider))
            if network.get("encryption_active"):
                detail += " " + i18n.t("Obsługa DoH jest włączona w kliencie DNS.")
            else:
                detail += " " + i18n.t(
                    "Zapytania mogą iść nieszyfrowanym UDP — włącz wariant DNS-over-HTTPS "
                    "w zakładce Sieć i DNS."
                )
                severity = SEVERITY_INFO
            findings.append(
                Finding(i18n.t("Sieć"), i18n.t("Ustawiono niestandardowy serwer DNS"), detail, severity)
            )
        else:
            findings.append(
                Finding(
                    i18n.t("Sieć"),
                    i18n.t("DNS pochodzi z routera lub od operatora"),
                    i18n.t(
                        "Zapytania DNS nie są filtrowane ani szyfrowane. Rozważ AdGuard DNS przez DoH "
                        "w zakładce Sieć i DNS."
                    ),
                    SEVERITY_INFO,
                    "dns_adguard_doh",
                )
            )
        virtual = [i for i in network.get("interfaces", []) if not i.get("physical")]
        if virtual:
            findings.append(
                Finding(
                    i18n.t("Sieć"),
                    i18n.t("Wykryto {count} wirtualnych kart sieciowych", count=len(virtual)),
                    i18n.t(
                        "Zmiany DNS są stosowane wyłącznie na kartach fizycznych z bramą domyślną — "
                        "to właśnie chroni przed utratą internetu przy wirtualizacji (Hyper-V, WSL)."
                    ),
                    SEVERITY_OK,
                )
            )

    firewall = report.firewall or {}
    if firewall:
        if firewall.get("available") and not firewall.get("all_profiles_on"):
            off = [name for name, enabled in firewall.get("profiles", {}).items() if not enabled]
            findings.append(
                Finding(
                    i18n.t("Zapora"),
                    i18n.t("Zapora Windows jest wyłączona dla niektórych profili"),
                    i18n.t(
                        "Profile bez ochrony: {profiles}. Komputer jest widoczny i podatny w tych sieciach.",
                        profiles=", ".join(off),
                    ),
                    SEVERITY_BAD,
                    "firewall_all_profiles",
                )
            )
        elif firewall.get("available"):
            findings.append(
                Finding(
                    i18n.t("Zapora"),
                    i18n.t("Zapora Windows działa dla wszystkich profili"),
                    i18n.t(
                        "Aktywne reguły: {total}. Reguły wykrywania sieci włączone: {discovery}.",
                        total=firewall.get("total_rules", 0),
                        discovery=firewall.get("discovery", 0),
                    ),
                    SEVERITY_OK,
                )
            )
        if firewall.get("rdp", 0) > 0:
            findings.append(
                Finding(
                    i18n.t("Zapora"),
                    i18n.t("Reguły Zdalnego pulpitu są włączone"),
                    i18n.t(
                        "Port 3389 jest dostępny w zaporze. Wyłącz Zdalny pulpit w zakładce "
                        "Bezpieczeństwo, jeśli nie używasz połączeń zdalnych."
                    ),
                    SEVERITY_WARN,
                    "disable_rdp",
                )
            )
        if firewall.get("sharing", 0) > 0:
            findings.append(
                Finding(
                    i18n.t("Zapora"),
                    i18n.t("Udostępnianie plików jest dozwolone"),
                    i18n.t(
                        "Włączone reguły udostępniania: {count}. W sieciach publicznych warto je wyłączyć.",
                        count=firewall.get("sharing", 0),
                    ),
                    SEVERITY_INFO,
                    "disable_file_sharing",
                )
            )

    if not report.restore_points:
        findings.append(
            Finding(
                i18n.t("Przywracanie"),
                i18n.t("Brak punktów przywracania systemu"),
                i18n.t(
                    "Przed zbiorczymi zmianami warto utworzyć punkt przywracania — to najprostsza droga "
                    "wycofania wszystkich modyfikacji naraz."
                ),
                SEVERITY_WARN,
                "create_restore_point",
            )
        )

    startup_count = len(report.startup_items)
    if startup_count > 15:
        findings.append(
            Finding(
                i18n.t("Start systemu"),
                i18n.t("Duża liczba programów w autostarcie ({count})", count=startup_count),
                i18n.t(
                    "Każdy z nich wydłuża logowanie i zajmuje pamięć. Rozważ wyłączenie zbędnych pozycji "
                    "w Menedżerze zadań."
                ),
                SEVERITY_INFO,
            )
        )

    if not findings:
        findings.append(
            Finding(
                i18n.t("System"),
                i18n.t("Nie wykryto problemów"),
                i18n.t("Wszystkie sprawdzone wskaźniki są w normie."),
                SEVERITY_OK,
            )
        )
    return findings


def _as_int(value: Any) -> int:
    try:
        return int(value) if value is not None else 0
    except (TypeError, ValueError):
        return 0


def _as_float(value: Any) -> float:
    try:
        return float(value) if value is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def _as_dict_list(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return []


def _as_str_dict_list(value: Any) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for item in _as_dict_list(value):
        result.append({str(k): str(v) for k, v in item.items()})
    return result


def format_report(report: SystemReport) -> str:
    """Czytelny raport tekstowy (do dziennika i do zapisu w pliku).

    Etykiety sa wyrównywane do wspolnej szerokosci wyliczanej z aktualnego
    jezyka, wiec kolumny nie rozjezdzaja sie po przelaczeniu na angielski
    (sztywne odstepy z wczesniejszej wersji zakladaly dlugosc polskich etykiet).
    """

    t = i18n.t

    wiersze: list[tuple[str, str]] = [
        (t("System"), report.os_label),
        (t("Administrator"), t("tak") if report.admin else t("NIE")),
        (t("Czas pracy"), report.uptime_text()),
        (
            t("Pamięć"),
            t("{percent:.0f}% z {total:.1f} GB", percent=report.memory_used_percent, total=report.memory_total_gb),
        ),
        (
            t("Procesy / usługi"),
            t("{processes} / {services} działających", processes=report.processes, services=report.services_running),
        ),
        (t("Ocena ogólna"), f"{report.score}/100"),
    ]
    szerokosc = max(len(etykieta) for etykieta, _ in wiersze) + 2

    lines: list[str] = []
    lines.append("=" * 72)
    lines.append(t("RAPORT STANU SYSTEMU — VLMN Project Sentinel"))
    lines.append("=" * 72)
    for etykieta, wartosc in wiersze:
        lines.append(f"{etykieta.ljust(szerokosc)}{wartosc}")

    if report.disks:
        lines.append("")
        lines.append(t("DYSKI"))
        for disk in report.disks:
            lines.append(
                t(
                    "  {drive:4} {free_gb:7.1f} GB wolnego z {size_gb:7.1f} GB ({free_percent:.0f}%)",
                    drive=str(disk.get("drive", "")),
                    free_gb=_as_float(disk.get("free_gb")),
                    size_gb=_as_float(disk.get("size_gb")),
                    free_percent=_as_float(disk.get("free_percent")),
                )
            )

    defender = report.defender
    if defender:
        lines.append("")
        lines.append("MICROSOFT DEFENDER")
        if not defender.get("available"):
            lines.append(t("  niedostępny: {error}", error=defender.get("error", "")))
        else:
            linie_defender = [
                (t("ochrona w czasie rzeczywistym"), _tak_nie(defender.get("realtime"), podkresl=False)),
                (t("blokowanie PUA"), _tak_nie(defender.get("pua") == 2, podkresl=False)),
                (t("ochrona chmurowa"), _tak_nie(defender.get("cloud"), podkresl=False)),
                (t("ochrona przed modyfikacją"), _tak_nie(defender.get("tamper"), podkresl=False)),
                (
                    t("definicje"),
                    f"{defender.get('signature_version', '?')} "
                    + t("({days} dni)", days=defender.get("signature_age_days", "?")),
                ),
                (
                    t("reguły ASR (blokowanie)"),
                    t("{block} z {total}", block=defender.get("asr_block_count", 0), total=defender.get("asr_total", 0)),
                ),
            ]
            szer = max(len(e) for e, _ in linie_defender) + 2
            for etykieta, wartosc in linie_defender:
                lines.append(f"  {etykieta.ljust(szer)}{wartosc}")

    network = report.network or {}
    if network:
        lines.append("")
        lines.append(t("SIEĆ I DNS"))
        lines.append(t("  resolver: {provider}", provider=i18n.t(network.get("provider_name", "?"))))
        lines.append(
            t("  DoH w kliencie DNS: {state}", state=_tak_nie(network.get("encryption_active"), podkresl=False))
        )
        karty = ", ".join(str(i) for i in network.get("internet_interfaces", []))
        lines.append(t("  karty internetowe: {cards}", cards=karty or t("brak")))

    firewall = report.firewall or {}
    if firewall and firewall.get("available"):
        lines.append("")
        lines.append(t("ZAPORA"))
        for name, enabled in firewall.get("profiles", {}).items():
            lines.append(f"  {name:8} {_tak_nie(enabled, podkresl=True, forma_zenska=True)}")

    lines.append("")
    lines.append(t("USTALENIA ({count})", count=len(report.findings)))
    for finding in report.findings:
        lines.append(
            f"  [{i18n.t(_SEVERITY_LABELS.get(finding.severity, '?')):7}] "
            f"{finding.area}: {finding.title}"
        )
        if finding.detail:
            lines.append(f"            {finding.detail}")

    lines.append("")
    lines.append(t("Czas zbierania: {seconds:.1f} s", seconds=report.duration_seconds))
    return "\n".join(lines)


_SEVERITY_LABELS = {
    SEVERITY_OK: "OK",
    SEVERITY_INFO: "INFO",
    SEVERITY_WARN: "UWAGA",
    SEVERITY_BAD: "PROBLEM",
}


def _tak_nie(wartosc: object, *, podkresl: bool, forma_zenska: bool = False) -> str:
    """Zwraca ``tak``/``NIE`` (albo ``włączona``/``WYŁĄCZONA``) w aktywnym jezyku."""

    t = i18n.t
    if podkresl:
        if forma_zenska:
            return t("włączona") if wartosc else t("WYŁĄCZONA")
        return t("włączony") if wartosc else t("WYŁĄCZONY")
    return t("tak") if wartosc else t("NIE")
