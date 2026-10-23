r"""Angielskie tlumaczenia katalogu opcji.

Struktura: ``{identyfikator_opcji: {"title": ..., "desc": ..., "risk": ...}}``.
Kluczowanie identyfikatorem (a nie tekstem zrodlowym) sprawia, ze zmiana
tresci polskiego opisu nie zrywa powiazania z tlumaczeniem.

Pola ``risk`` sa podane tylko tam, gdzie opcja jest oznaczona jako ryzykowna.
Brak wpisu oznacza wyswietlenie tekstu polskiego.
"""

from __future__ import annotations

CATALOG_EN: dict[str, dict[str, str]] = {
    # ------------------------------------------------------------------ #
    # Prywatnosc
    # ------------------------------------------------------------------ #
    "disable_telemetry": {
        "title": "Reduce telemetry to the minimum",
        "desc": (
            "Sets the diagnostic data level to the required minimum (security level) through group "
            "policy and stops the Connected User Experiences and Telemetry service. The original "
            "version only wrote AllowTelemetry, which Windows 11 overwrote with the value 3 anyway."
        ),
    },
    "disable_advertising_id": {
        "title": "Disable the advertising ID",
        "desc": (
            "Removes the unique identifier used to profile ads in Microsoft Store apps and blocks "
            "content suggestions in the Start menu."
        ),
    },
    "disable_activity_history": {
        "title": "Disable activity history",
        "desc": (
            "Stops recording which applications and documents are opened, and stops syncing that "
            "history with the Microsoft cloud (timeline / activity history)."
        ),
    },
    "disable_location_tracking": {
        "title": "Disable location for applications",
        "desc": "Blocks desktop and Store apps from accessing device location data.",
        "risk": "Weather apps, maps and time zone detection will stop working correctly.",
    },
    "disable_cortana_search_web": {
        "title": "Disable web search from the taskbar",
        "desc": (
            "Windows Search stops sending your phrases to Bing and stops showing internet results. "
            "This shortens search response time and limits leakage of the file names and passwords "
            "you type."
        ),
    },
    "disable_suggestions": {
        "title": "Disable suggestions and ads in the system",
        "desc": (
            "Removes suggested apps in the Start menu, hints in Explorer, ads on the lock screen "
            "and Windows promotional notifications."
        ),
    },
    "disable_lockscreen_spotlight": {
        "title": "Disable Windows Spotlight and lock screen ads",
        "desc": "The lock screen stops downloading wallpapers from the cloud and stops showing promotional content.",
    },
    "disable_error_reporting": {
        "title": "Disable error reporting (WER)",
        "desc": (
            "Stops sending application crash dumps to Microsoft. Those dumps can contain memory "
            "fragments with personal data."
        ),
    },
    "disable_smart_app_control_telemetry": {
        "title": "Stop sharing diagnostic data from apps",
        "desc": "Blocks Microsoft Store apps from sending usage data.",
    },
    "http_accept_language_optout": {
        "title": "Do not share your language with websites",
        "desc": "Browsers stop sending the Accept-Language header, which makes language-based profiling harder.",
    },

    # ------------------------------------------------------------------ #
    # Bezpieczenstwo
    # ------------------------------------------------------------------ #
    "disable_rdp": {
        "title": "Disable Remote Desktop (RDP)",
        "desc": (
            "Sets fDenyTSConnections=1, disables firewall rules for port 3389 and turns off the "
            "helper services. The original version only changed the registry value, leaving the "
            "firewall rules active."
        ),
    },
    "disable_remote_registry": {
        "title": "Disable remote registry access",
        "desc": (
            "The Remote Registry service is disabled by default; this option enforces that state "
            "and prevents it from starting again. The original version detected the state by "
            "searching for the English words DISABLED/STOPPED in sc query output, which never "
            "worked on a Polish system."
        ),
    },
    "disable_remote_assistance": {
        "title": "Disable Remote Assistance",
        "desc": "Blocks remote assistance invitations and disables the Remote Assistance firewall rule group.",
    },
    "show_extensions": {
        "title": "Show extensions for known file types",
        "desc": (
            "Visible extensions protect against double-extension attacks (invoice.pdf.exe looks like "
            "invoice.pdf). The original version changed HideFileExt only for the current user and "
            "did not restart Explorer, so the effect appeared only after a restart."
        ),
    },
    "show_hidden_files": {
        "title": "Show hidden and system files and folders",
        "desc": "Hiding system files lets malware conceal itself from the user.",
    },
    "disable_autorun": {
        "title": "Disable AutoPlay for all media",
        "desc": (
            "Blocks automatically running content from discs, USB sticks and memory cards — a "
            "classic infection vector through removable media."
        ),
    },
    "lsass_ppl": {
        "title": "Protect the LSASS process (RunAsPPL)",
        "desc": (
            "Runs the Local Security Authority Subsystem Service as a protected process, which "
            "blocks code injection and dumping of password hashes. Requires a restart."
        ),
    },
    "disable_lmhash": {
        "title": "Stop storing LM hashes and enforce NTLMv2",
        "desc": (
            "LM hashes are trivially crackable. This option enforces NTLMv2 with session "
            "negotiation and stops legacy hashes from being stored in the SAM database."
        ),
        "risk": "Very old systems (Windows XP/2000) will no longer be able to authenticate in this network.",
    },
    "disable_wdigest_cleartext": {
        "title": "Stop storing passwords in memory (WDigest)",
        "desc": (
            "Blocks storing passwords in cleartext in LSASS memory, which tools such as Mimikatz "
            "read directly."
        ),
    },
    "enable_uac_prompt": {
        "title": "Require UAC confirmation for administrators",
        "desc": (
            "Sets ConsentPromptBehaviorAdmin=1 (prompt on the secure desktop) and enables admin "
            "approval mode. Protects against silent privilege escalation by malware."
        ),
        "risk": "Every operation requiring administrator privileges will be confirmed on a separate desktop.",
    },
    "defender_realtime": {
        "title": "Real-time protection",
        "desc": "The core Defender layer — scanning files when they are opened. It should stay enabled.",
    },
    "defender_behavior_monitoring": {
        "title": "Behavior monitoring",
        "desc": "Heuristic analysis of process behaviour — detects unknown threats and ransomware.",
    },
    "defender_pua": {
        "title": "Block potentially unwanted applications (PUA)",
        "desc": (
            "Blocks adware, riskware, cryptocurrency miners and installers that bundle junk "
            "software. The original version detected the state by searching for the digit 2 in "
            "PowerShell output, which also matched version numbers."
        ),
    },
    "defender_cloud": {
        "title": "Cloud-delivered protection (advanced)",
        "desc": (
            "Sends suspicious files to Microsoft's cloud for analysis and blocks them before they "
            "run (Block at First Seen). Required by the ASR ransomware protection rule."
        ),
    },
    "defender_controlled_folder": {
        "title": "Controlled folder access",
        "desc": (
            "Protects Documents, Pictures and Desktop from modification by unauthorised processes — "
            "the most effective built-in ransomware protection."
        ),
        "risk": "Some programs (editors, games saving to Documents) may be blocked — add them to exclusions.",
    },
    "defender_check_signatures": {
        "title": "Check files downloaded from the network when opened",
        "desc": "Enables reputation checks on downloaded files (IOAVProtection) plus archive and script scanning.",
    },
    "firewall_all_profiles": {
        "title": "Windows Firewall enabled for all profiles",
        "desc": (
            "Enforces an enabled firewall with default inbound blocking for the Domain, Private "
            "and Public profiles. The application does not allow the firewall to be turned off."
        ),
    },
    "disable_smb_v1": {
        "title": "Disable the SMBv1 protocol",
        "desc": (
            "SMBv1 is vulnerable to EternalBlue (WannaCry, NotPetya) and should not be running by "
            "default. Requires a computer restart."
        ),
    },
    "disable_llmnr": {
        "title": "Disable LLMNR and NetBIOS (multicast)",
        "desc": (
            "These protocols let an attacker on the same network impersonate the resolver and steal "
            "NTLM hashes (Responder). Disabling them means you must use FQDNs instead of short "
            "host names."
        ),
        "risk": "On networks without DNS, short computer names may stop working.",
    },
    "require_signin_wake": {
        "title": "Require sign-in after waking",
        "desc": "Blocks access to the session after resuming from sleep or after the screen is locked.",
    },
}

# --------------------------------------------------------------------------- #
# Reguly ASR - identyfikatory sa tworzone jako ``asr_<rule.key>``
# --------------------------------------------------------------------------- #

_ASR_EN: dict[str, dict[str, str]] = {
    "email_exe": {
        "title": "Block executable content from email and webmail",
        "desc": (
            "Prevents .exe, .dll, .scr and scripts downloaded through a mail client or webmail from "
            "running. This is the most common ransomware delivery vector."
        ),
    },
    "office_child": {
        "title": "Block Office applications from creating child processes",
        "desc": (
            "Stops Word, Excel, PowerPoint and Outlook from launching other programs. Blocks macros "
            "that spawn cmd.exe, powershell.exe or rundll32.exe."
        ),
    },
    "office_exe_content": {
        "title": "Block Office applications from creating executable content",
        "desc": "Stops Office applications from writing .exe, .dll and script files to disk.",
    },
    "office_inject": {
        "title": "Block Office applications from injecting code into other processes",
        "desc": "Stops Office applications from injecting code into other processes.",
    },
    "office_macro_win32": {
        "title": "Block Win32 API calls from Office macros",
        "desc": "Cuts off VBA macros from the Win32 API used to download payloads.",
    },
    "office_comm_child": {
        "title": "Block Office communication applications from creating child processes",
        "desc": "Applies to Outlook and Teams — blocks spawning of child processes.",
    },
    "ransomware": {
        "title": "Advanced ransomware protection",
        "desc": (
            "Blocks unknown executable files and processes that launch from directories associated "
            "with ransomware distribution. Requires cloud-delivered protection to be enabled."
        ),
        "risk": (
            "May block legitimate software. Enable Audit mode first and review the event log "
            "before switching to Block."
        ),
    },
    "obfuscated": {
        "title": "Block execution of obfuscated scripts",
        "desc": (
            "Detects PowerShell, JavaScript and VBScript scripts with obfuscation characteristics "
            "(base64 encoding, dynamic Invoke-Expression, packed code)."
        ),
        "risk": (
            "May block legitimate software. Enable Audit mode first and review the event log "
            "before switching to Block."
        ),
    },
    "js_vbs_exe": {
        "title": "Block JavaScript or VBScript from launching downloaded executable content",
        "desc": "Stops JS and VBScript scripts from running downloaded executable files.",
    },
    "prevalence": {
        "title": "Block executable files unless they meet a prevalence, age or trusted list criterion",
        "desc": (
            "Blocks .exe/.dll/.scr files that are not popular in the Microsoft ecosystem, are very "
            "new, or are not on a trusted list. Effective, but can produce false positives with "
            "niche software — enable Audit mode first."
        ),
        "risk": (
            "May block legitimate software. Enable Audit mode first and review the event log "
            "before switching to Block."
        ),
    },
    "lsass": {
        "title": "Block credential stealing from the Windows local security authority subsystem",
        "desc": (
            "Prevents other programs from opening lsass.exe — blocks dumping passwords and NTLM "
            "hashes with tools such as Mimikatz."
        ),
        "risk": (
            "May block legitimate software. Enable Audit mode first and review the event log "
            "before switching to Block."
        ),
    },
    "copied_tools": {
        "title": "Block use of copied or impersonated system tools",
        "desc": (
            "Detects files impersonating system tools (PsExec, WMIC) that are run from unusual "
            "locations."
        ),
        "risk": (
            "May block legitimate software. Enable Audit mode first and review the event log "
            "before switching to Block."
        ),
    },
    "psexec_wmi": {
        "title": "Block process creations originating from PSExec and WMI commands",
        "desc": (
            "Remote execution through PsExec/WMI is a typical lateral movement technique. Do not "
            "enable if you use remote administration tools."
        ),
        "risk": (
            "May block legitimate software. Enable Audit mode first and review the event log "
            "before switching to Block."
        ),
    },
    "wmi_persistence": {
        "title": "Block persistence through WMI event subscription",
        "desc": "Prevents malware from persisting through WMI event filters and consumers.",
    },
    "usb": {
        "title": "Block untrusted and unsigned processes that run from USB",
        "desc": "Stops unsigned files from running on USB sticks and external drives.",
        "risk": (
            "May block legitimate software. Enable Audit mode first and review the event log "
            "before switching to Block."
        ),
    },
    "signed_driver": {
        "title": "Block abuse of exploited vulnerable signed drivers",
        "desc": (
            "Protects against the BYOVD technique — loading legitimately signed but vulnerable "
            "drivers in order to disable security software. May need an exclusion list on older "
            "hardware."
        ),
        "risk": (
            "May block legitimate software. Enable Audit mode first and review the event log "
            "before switching to Block."
        ),
    },
    "safe_mode": {
        "title": "Block rebooting the machine into Safe Mode",
        "desc": (
            "Prevents forcing Safe Mode, where Defender is disabled — a technique used to remove "
            "protection before encrypting files."
        ),
    },
    "adobe_child": {
        "title": "Block Adobe Reader from creating child processes",
        "desc": "Stops Adobe Reader from launching other programs — a vector through malicious PDFs.",
    },
    "webshell": {
        "title": "Block Webshell creation for Servers",
        "desc": "Applies to web servers (IIS) — blocks the server process from writing webshells.",
    },
}

for _key, _entry in _ASR_EN.items():
    CATALOG_EN[f"asr_asr_{_key}"] = dict(_entry)

# --------------------------------------------------------------------------- #
# Siec i DNS
# --------------------------------------------------------------------------- #

CATALOG_EN.update({
    "dns_adguard_doh": {
        "title": "AdGuard DNS over DNS-over-HTTPS",
        "desc": (
            "Sets the AdGuard resolver (94.140.14.14 / 94.140.15.15) with DoH encryption and "
            "enables UDP fallback in case DoH is blocked. The change applies only to physical "
            "adapters with a default gateway — Hyper-V, WSL and Bluetooth adapters are skipped. "
            "The server is tested before the change is applied, and if it does not respond the "
            "configuration is rolled back automatically."
        ),
    },
    "dns_adguard_plain": {
        "title": "AdGuard DNS without encryption (UDP/TCP)",
        "desc": (
            "A variant for routers and networks where DoH is blocked. It filters ads and trackers "
            "the same way, but queries are visible to the network operator."
        ),
    },
    "dns_adguard_family": {
        "title": "AdGuard DNS — Family Protection",
        "desc": "The AdGuard resolver with adult content blocking and enforced Safe Search.",
    },
    "dns_cloudflare_doh": {
        "title": "Cloudflare 1.1.1.1 over DoH",
        "desc": (
            "The fastest public resolver, without content filtering. A good choice when AdGuard "
            "blocks a domain you need."
        ),
    },
    "dns_quad9_doh": {
        "title": "Quad9 over DoH",
        "desc": "Filters phishing and malware domains without blocking ads. A good alternative to AdGuard.",
    },
    "dns_automatic": {
        "title": "Restore DNS from DHCP (router/ISP)",
        "desc": (
            "Removes static DNS addresses from all internet-facing adapters and returns to "
            "automatic settings. This is the safe alternative to the original command "
            "netsh interface ip delete dns \"*\" all, which also wiped DNS on virtual adapters and "
            "left the computer without internet access."
        ),
    },
    "disable_network_discovery": {
        "title": "Disable network discovery",
        "desc": (
            "Disables the firewall rule group Network Discovery and the SSDP/UPnP host services, "
            "so the computer no longer announces itself on the local network. The rule group is "
            "identified by a language-independent resource identifier, so it also works on a "
            "Polish installation."
        ),
    },
    "disable_file_sharing": {
        "title": "Disable file and printer sharing",
        "desc": "Closes SMB ports (445) to the outside — the computer stops appearing in Network Neighbourhood.",
        "risk": "You will no longer be able to access shares published from this computer.",
    },
    "disable_ics": {
        "title": "Disable Internet Connection Sharing (ICS)",
        "desc": "Blocks the service that turns the computer into a router and NAT for other devices.",
    },
    "net_throttling": {
        "title": "Disable multimedia bandwidth throttling",
        "desc": (
            "Sets NetworkThrottlingIndex to the maximum value, which disables the artificial "
            "network throttling introduced for multimedia applications."
        ),
    },
    "tcp_autotuning": {
        "title": "Enable TCP auto-tuning and ECN",
        "desc": (
            "Restores the normal level of TCP receive-window auto-tuning and enables ECN. Improves "
            "throughput on high-latency links."
        ),
    },
    "dns_prefetch_optimizations": {
        "title": "Shorten DNS client timeouts",
        "desc": (
            "Reduces the number of retries and the wait time for a resolver response, and limits "
            "negative caching — which removes the impression of a \"hanging\" network when the "
            "resolver is slow."
        ),
    },
    "disable_nla_probe_privacy": {
        "title": "Disable Microsoft network probing (NCSI)",
        "desc": (
            "Windows checks internet access by contacting Microsoft servers every time you "
            "connect. Disabling it removes that traffic, but the network icon may report \"no "
            "internet access\" even though the network works."
        ),
        "risk": (
            "The network icon may incorrectly show no internet access; Store apps may limit their "
            "functionality."
        ),
    },
})

# --------------------------------------------------------------------------- #
# Wydajnosc
# --------------------------------------------------------------------------- #

CATALOG_EN.update({
    "opt_ultimate_power": {
        "title": "Ultimate Performance power plan",
        "desc": (
            "Activates the Ultimate Performance plan. A fix over the original version: "
            "powercfg -duplicatescheme creates a copy with a NEW GUID, so the application parses "
            "that GUID and activates the copy, and removes it when the option is disabled, "
            "returning to the balanced plan. The original activated the template GUID, which does "
            "not exist on a clean system."
        ),
    },
    "opt_processor_min_state": {
        "title": "Lower the minimum processor state to 5%",
        "desc": (
            "Lets the processor drop its clock speed when idle, reducing temperature and fan noise "
            "without affecting performance under load."
        ),
    },
    "opt_disable_sleep": {
        "title": "Do not sleep on AC power",
        "desc": (
            "Disables automatic sleep and hibernation when running from the wall socket (the "
            "monitor still turns off after 10 minutes)."
        ),
    },
    "opt_disable_fast_startup": {
        "title": "Disable fast startup",
        "desc": (
            "Fast startup saves the system kernel to the hibernation file, so a restart does not "
            "refresh drivers or services — some changes from this application then required a full "
            "shutdown instead of a restart. Disabling it makes a restart really reset the system."
        ),
    },
    "opt_disable_hibernation": {
        "title": "Disable hibernation (frees hiberfil.sys)",
        "desc": "Removes hiberfil.sys from the system drive — usually several GB of free space.",
        "risk": "Disabling hibernation also blocks fast startup and the S4 power saving mode.",
    },
    "opt_gpu_schedule": {
        "title": "Hardware-accelerated GPU scheduling",
        "desc": (
            "Moves GPU task queuing from the driver to the system (HwSchMode=2), which reduces "
            "latency in DirectX 12. Requires a restart."
        ),
    },
    "opt_mitigations_off": {
        "title": "Disable CPU vulnerability mitigations (Spectre/Meltdown)",
        "desc": (
            "Removes the microcode mitigations for CPU vulnerabilities, giving a noticeable "
            "performance increase in games and applications that make heavy use of system calls."
        ),
        "risk": (
            "Lowers security: the processor becomes vulnerable to Spectre/Meltdown. Recommended "
            "only on a gaming machine with no sensitive data."
        ),
    },
    "opt_system_responsiveness": {
        "title": "Priority for multimedia and games (SystemResponsiveness)",
        "desc": (
            "Reserves fewer resources for network tasks and sets the game priority in the "
            "SystemProfile, which stabilises frame times."
        ),
    },
    "opt_fsutil_access": {
        "title": "Disable last access time updates",
        "desc": (
            "NTFS stops writing the file-read timestamp, reducing the number of write operations. "
            "A fix over the original version: the state is read from the registry instead of "
            "searching for the digit 1 in fsutil output (which matched version numbers and labels)."
        ),
    },
    "opt_fsutil_8dot3": {
        "title": "Disable 8.3 name creation",
        "desc": "Speeds up operations on directories with a large number of files. Does not affect existing files.",
    },
    "opt_long_paths": {
        "title": "Enable long path support (over 260 characters)",
        "desc": (
            "Removes the MAX_PATH limit for applications that declare support for it — helps when "
            "copying deep directory trees."
        ),
    },
    "opt_storage_sense": {
        "title": "Enable Storage Sense",
        "desc": (
            "Automatically removes temporary files and empties the Recycle Bin in the background, "
            "without creating scheduled tasks."
        ),
    },
    "opt_disable_superfetch": {
        "title": "Disable SysMain (Superfetch)",
        "desc": (
            "Stops preloading applications into memory. On NVMe/SSD drives the gain is small, but "
            "it removes periodic background disk load. On HDD drives disabling it noticeably "
            "worsens smoothness — hence the option is marked as risky."
        ),
        "risk": "On spinning disks (HDD) the system will feel slower.",
    },
    "opt_disable_wsearch": {
        "title": "Disable file indexing (Windows Search)",
        "desc": (
            "Disables the file indexer, which constantly loads the disk and processor. Searching "
            "in Explorer still works but becomes slower."
        ),
        "risk": "File search in the Start menu and Explorer becomes significantly slower.",
    },
    "opt_cleanup_temp_now": {
        "title": "Clean temporary files now",
        "desc": (
            "Removes files from Windows\\Temp and the user's temporary folder that are older than "
            "30 minutes (files in use by running applications are skipped) and clears the DNS cache."
        ),
    },
    "opt_flush_dns_now": {
        "title": "Clear the DNS cache",
        "desc": (
            "Removes stored DNS answers. Useful after changing the resolver or when connections fail."
        ),
    },
    "opt_trim_disks": {
        "title": "Optimise drives (TRIM / defragmentation)",
        "desc": "Runs drive optimisation: TRIM for SSD/NVMe, defragmentation for spinning disks.",
    },
    "opt_disk_health": {
        "title": "Check drive health",
        "desc": "Reads SMART state and the condition of NVMe/SATA drives (read-only, changes nothing).",
    },
})

# --------------------------------------------------------------------------- #
# Gry
# --------------------------------------------------------------------------- #

CATALOG_EN.update({
    "opt_game_mode": {
        "title": "Game Mode",
        "desc": (
            "Windows prioritises the game over background processes and limits notifications. "
            "Recommended to keep enabled on Windows 11."
        ),
    },
    "opt_disable_game_bar": {
        "title": "Disable Game Bar and the Xbox overlay",
        "desc": (
            "Removes the Xbox Game Bar overlay that captures keyboard shortcuts and is drawn over "
            "the game. Reduces background processes and eliminates micro-stutter when the overlay "
            "opens."
        ),
    },
    "opt_fullscreen_optimizations": {
        "title": "Disable fullscreen optimisations globally",
        "desc": (
            "Forces true exclusive fullscreen, bypassing desktop composition (DWM). Gives lower "
            "input latency in older games, but may cause problems with Alt+Tab and overlays."
        ),
        "risk": "May make Alt+Tab switching harder and disable overlays (Discord, GeForce Experience).",
    },
    "opt_visual_effects_performance": {
        "title": "Set visual effects for best performance",
        "desc": (
            "Disables interface animations, shadows and transparency while keeping font smoothing. "
            "Noticeably improves responsiveness on weaker machines and over Remote Desktop."
        ),
        "risk": "The interface loses animations and shadows — it looks plainer but responds faster.",
    },
    "opt_disable_xbox_services": {
        "title": "Disable Xbox Live services",
        "desc": (
            "Stops the Xbox services running in the background (authentication, cloud saves, "
            "network). Do not enable if you use Xbox Game Pass on PC or cloud saves."
        ),
        "risk": "Xbox Game Pass, achievements and cloud saves will stop working.",
    },
    "opt_game_dvr_schedule_off": {
        "title": "Disable background recording tasks",
        "desc": "Disables the scheduled gameplay recording tasks that start together with games.",
    },
})

# --------------------------------------------------------------------------- #
# Wyglad i Eksplorator
# --------------------------------------------------------------------------- #

CATALOG_EN.update({
    "ui_taskbar_alignment_left": {
        "title": "Align the taskbar to the left",
        "desc": (
            "Restores the classic position of the Start button on the left. Available only on "
            "Windows 11 (the TaskbarAl value does not exist on Windows 10)."
        ),
    },
    "ui_hide_copilot": {
        "title": "Hide the Copilot button from the taskbar",
        "desc": "Removes the Copilot assistant button from the taskbar (Windows 11 22H2 and newer).",
    },
    "ui_hide_task_view": {
        "title": "Hide the Task View button",
        "desc": "Removes the Task View button (the two-rectangle icon) from the taskbar.",
    },
    "ui_hide_widgets": {
        "title": "Hide widgets on the taskbar",
        "desc": (
            "Disables the widgets icon and the msedgewebview2 process started in the background to "
            "render the news and weather panel."
        ),
    },
    "ui_hide_search_taskbar": {
        "title": "Shrink the taskbar search box",
        "desc": "Replaces the large search box with an icon, freeing space for pinned applications.",
    },
    "ui_seconds_in_clock": {
        "title": "Show seconds in the system clock",
        "desc": (
            "Available on Windows 11 22H2 and newer; on Windows 10 the value is ignored by the system."
        ),
    },
    "ui_show_tray_icons": {
        "title": "Show all icons in the notification area",
        "desc": (
            "Disables hiding application icons in the system tray — all are visible without "
            "expanding the arrow."
        ),
    },
    "ui_classic_context_menu": {
        "title": "Restore the classic context menu",
        "desc": (
            "Replaces the new Windows 11 menu with a Show more options button by the classic, "
            "full menu known from Windows 10. The keyboard shortcut still works."
        ),
    },
    "ui_explorer_this_pc": {
        "title": "Open Explorer at This PC",
        "desc": "Explorer starts from the drives view instead of Quick access / Home.",
    },
    "ui_show_file_transfer_details": {
        "title": "Show the detailed file transfer dialog",
        "desc": "The file transfer dialog shows a speed graph and details instead of the simplified view.",
    },
    "ui_disable_snap_assist": {
        "title": "Disable Snap Assist",
        "desc": (
            "Removes the window layout suggestions that appear when hovering over the maximise "
            "button (Windows 11)."
        ),
    },
    "ui_window_animations_off": {
        "title": "Disable window animations and on-demand scroll bars",
        "desc": "Windows appear and disappear instantly, without animation — the interface responds faster.",
    },
})

# --------------------------------------------------------------------------- #
# Aplikacje i uslugi
# --------------------------------------------------------------------------- #

CATALOG_EN.update({
    "app_disable_autostart_telemetry_tasks": {
        "title": "Disable telemetry scheduled tasks",
        "desc": (
            "Disables the scheduled tasks that collect diagnostic data, report compatibility and "
            "gather data for the Connected User Experiences service."
        ),
    },
    "app_disable_maps_service": {
        "title": "Disable the downloaded maps service",
        "desc": "Stops the service caching offline maps — useless if you do not use the Maps app.",
    },
    "app_disable_print_spooler": {
        "title": "Disable the print spooler service",
        "desc": (
            "Stops the Print Spooler service, which was the vector for the PrintNightmare attacks. "
            "Disable it if no printer is connected to this computer."
        ),
        "risk": "Printing (including printing to PDF from some programs) will stop working.",
    },
    "app_disable_fax": {
        "title": "Disable the fax service",
        "desc": "Removes the unused fax service from the system.",
    },
    "app_disable_retail_demo": {
        "title": "Disable the retail demo service",
        "desc": "The RetailDemo service is used on shop-floor computers and has no use at home.",
    },
    "app_disable_windows_tips": {
        "title": "Disable Windows tips notifications",
        "desc": "Removes system suggestions, new-feature notifications and satisfaction surveys.",
    },
    "app_disable_autoplay_all": {
        "title": "Disable background app launch",
        "desc": "Blocks Store apps from running in the background after being closed (BackgroundAccessApplications).",
    },
    "app_disable_windows_update_auto": {
        "title": "Defer automatic updates (manual control)",
        "desc": (
            "Sets Windows Update to notify before downloading instead of installing automatically, "
            "and extends the grace period before a restart. The application does NOT disable "
            "updates completely — disabling security patches is dangerous."
        ),
        "risk": "Updates will require manual approval — remember to install them regularly.",
    },
    "app_pause_delivery_optimization": {
        "title": "Disable peer-to-peer update sharing",
        "desc": (
            "Stops Delivery Optimization, which sends update fragments to other computers on the "
            "internet and occupies your upload bandwidth."
        ),
    },
    "app_remove_bloatware": {
        "title": "Remove pre-installed apps (Bing, Xbox, Clipchamp etc.)",
        "desc": (
            "Uninstalls advertising and unused system app packages. The list is explicit and "
            "limited to packages commonly regarded as unnecessary — the application does not "
            "remove Calculator, Photos, Notepad or the Store."
        ),
        "risk": (
            "Uninstallation cannot be undone with one click — restoring requires reinstalling "
            "from the Microsoft Store."
        ),
    },
    "app_disable_onedrive_autostart": {
        "title": "Disable OneDrive autostart",
        "desc": (
            "Removes OneDrive from autostart and stops background synchronisation. Already "
            "synchronised files remain on the disk."
        ),
        "risk": "OneDrive synchronisation stops — cloud files will not be updated locally.",
    },
})
