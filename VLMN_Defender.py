import sys
import os
import subprocess
import ctypes
import time
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QCheckBox, QMessageBox, QTabWidget, QGroupBox, 
    QTextEdit, QScrollArea, QFrame, QSizePolicy, QProgressBar
)
from PyQt6.QtCore import Qt, QPoint, QThread, pyqtSignal, QSize
from PyQt6.QtGui import QFont, QIcon, QColor, QPalette

# --- Sprawdzenie uprawnień administratora ---
def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

def run_as_admin():
    if not is_admin():
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, f'"{os.path.abspath(sys.argv[0])}"', None, 1
        )
        sys.exit(0)

# --- Wątek roboczy (zapobiega zamrażaniu GUI) ---
class WorkerThread(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()
    
    def __init__(self, commands, create_restore_point=False):
        super().__init__()
        self.commands = commands
        self.create_restore_point = create_restore_point

    def run(self):
        # 1. Tworzenie punktu przywracania (opcjonalne)
        if self.create_restore_point:
            self.log_signal.emit("⏳ Tworzenie Punktu Przywracania Systemu (to może chwilę potrwać)...")
            try:
                subprocess.run('powershell.exe -Command "Enable-ComputerRestore -Drive C:"', shell=True)
                cmd_restore = 'powershell.exe -Command "Checkpoint-Computer -Description \'VLMN Backup\' -RestorePointType MODIFY_SETTINGS"'
                result = subprocess.run(cmd_restore, shell=True, capture_output=True, text=True)
                if result.returncode == 0:
                    self.log_signal.emit("✅ Punkt przywracania utworzony pomyślnie.")
                else:
                    self.log_signal.emit(f"⚠️ Nie udało się utworzyć punktu przywracania: {result.stderr.strip()}")
            except Exception as e:
                self.log_signal.emit(f"⚠️ Błąd przywracania: {str(e)}")

        # 2. Wykonywanie komend
        total = len(self.commands)
        for i, cmd in enumerate(self.commands):
            self.log_signal.emit(f"⚙️ [{i+1}/{total}] Wykonywanie: {cmd[:60]}...")
            try:
                timeout_val = 120 if "Update-MpSignature" in cmd else 30
                result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout_val)
                
                if result.returncode == 0:
                    self.log_signal.emit(f"   ✅ OK")
                else:
                    self.log_signal.emit(f"   ❌ BŁĄD")
            except subprocess.TimeoutExpired:
                 self.log_signal.emit(f"   ❌ TIMEOUT")
            except Exception as e:
                self.log_signal.emit(f"   ❌ Wyjątek: {str(e)}")
            
            time.sleep(0.1)

        self.finished_signal.emit()

# --- Funkcje pomocnicze ---
def add_startup_cleanup():
    task_name = "VLMN_Cleanup_OnStartup"
    script_path = os.path.join(os.environ['SystemRoot'], 'Temp', 'vlmn_cleanup.bat')
    content = '@echo off\ndel /s /q "C:\\Windows\\Temp\\*"\ndel /s /q "%temp%\\*"\nexit'
    try:
        with open(script_path, 'w') as f:
            f.write(content)
    except PermissionError:
        return False, "Brak uprawnień."

    cmd = f'schtasks /create /tn "{task_name}" /tr "{script_path}" /sc onstart /rl highest /f'
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return result.returncode == 0, result.stderr

def remove_startup_cleanup():
    result = subprocess.run('schtasks /delete /tn "VLMN_Cleanup_OnStartup" /f', shell=True, capture_output=True, text=True)
    return result.returncode == 0, result.stderr

# --- Custom Title Bar ---
class TitleBar(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(15, 5, 15, 5)
        self.setFixedHeight(50)

        title_lbl = QLabel("🛡️ VLMN Defender")
        title_lbl.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title_lbl.setStyleSheet("color: #4fc3f7;")
        self.layout.addWidget(title_lbl)
        self.layout.addStretch()

        btn_style = """
            QPushButton { background: transparent; color: #aaa; border: none; font-size: 16px; font-weight: bold; }
            QPushButton:hover { background: #333; color: white; border-radius: 5px; }
        """
        self.btn_min = QPushButton("─")
        self.btn_min.setFixedSize(30, 30)
        self.btn_min.setStyleSheet(btn_style)
        self.btn_min.clicked.connect(self.parent.showMinimized)
        
        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedSize(30, 30)
        self.btn_close.setStyleSheet(btn_style.replace("#333", "#c62828"))
        self.btn_close.clicked.connect(self.parent.close)

        self.layout.addWidget(self.btn_min)
        self.layout.addWidget(self.btn_close)

        self.start = QPoint(0, 0)
        self.pressing = False

    def mousePressEvent(self, event):
        self.start = self.mapToGlobal(event.pos())
        self.pressing = True

    def mouseMoveEvent(self, event):
        if self.pressing:
            end = self.mapToGlobal(event.pos())
            movement = end - self.start
            self.parent.setGeometry(self.parent.x() + movement.x(),
                                  self.parent.y() + movement.y(),
                                  self.parent.width(),
                                  self.parent.height())
            self.start = end

    def mouseReleaseEvent(self, event):
        self.pressing = False

# --- Główna aplikacja ---
class VLMNDefenderApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(1000, 750)
        
        self.container = QFrame()
        self.container.setObjectName("MainFrame")
        self.container.setStyleSheet("""
            QFrame#MainFrame {
                background-color: #121212;
                border: 1px solid #333;
                border-radius: 15px;
            }
            QWidget { font-family: 'Segoe UI'; }
            QLabel { color: #e0e0e0; font-size: 14px; }
            QCheckBox { color: #d0d0d0; font-size: 13px; spacing: 8px; }
            QCheckBox::indicator { width: 18px; height: 18px; border-radius: 3px; border: 1px solid #555; background: #222; }
            QCheckBox::indicator:checked { background: #4fc3f7; border-color: #4fc3f7; }
            
            /* POPRAWIONE USTAWIENIA GRUPOWANIA (ZAPOBIEGA UCINANIU TYTUŁÓW) */
            QGroupBox { 
                border: 1px solid #333; 
                border-radius: 8px; 
                margin-top: 25px; 
                padding-top: 20px; 
                background: #1a1a1a; 
            }
            QGroupBox::title { 
                subcontrol-origin: margin; 
                subcontrol-position: top left;
                left: 10px; 
                top: 5px; 
                padding: 0 8px; 
                color: #4fc3f7; 
                font-weight: bold; 
                background-color: #121212; 
            }
            
            QPushButton.action-btn {
                background-color: #2e7d32; color: white; border: none; padding: 12px; border-radius: 6px; font-weight: bold;
            }
            QPushButton.action-btn:hover { background-color: #388e3c; }
            
            QTabWidget::pane { border: none; }
            QTabBar::tab { background: #1e1e1e; color: #aaa; padding: 10px 25px; margin-right: 2px; border-top-left-radius: 8px; border-top-right-radius: 8px; }
            QTabBar::tab:selected { background: #2d2d2d; color: #4fc3f7; font-weight: bold; }
            
            QTextEdit { background-color: #0d0d0d; color: #00e676; border: 1px solid #333; border-radius: 5px; font-family: Consolas; }
            QScrollBar:vertical { background: #121212; width: 10px; }
            QScrollBar::handle:vertical { background: #444; border-radius: 5px; }
        """)
        
        self.setCentralWidget(self.container)
        self.main_layout = QVBoxLayout(self.container)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        self.title_bar = TitleBar(self)
        self.main_layout.addWidget(self.title_bar)

        self.content_layout = QVBoxLayout()
        self.content_layout.setContentsMargins(20, 10, 20, 20)
        self.main_layout.addLayout(self.content_layout)

        self.tabs = QTabWidget()
        self.content_layout.addWidget(self.tabs)

        self._init_quick_tab()
        self._init_manual_tab()

        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumHeight(150)
        self.content_layout.addWidget(QLabel("Log operacji:"))
        self.content_layout.addWidget(self.console)
        
        self.status_bar = QLabel("Gotowy")
        self.status_bar.setStyleSheet("color: #888; font-size: 12px; margin-top: 5px;")
        self.content_layout.addWidget(self.status_bar)

    def _init_quick_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(20)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addWidget(QLabel("<h2>Witaj w VLMN Defender</h2><p style='color:#aaa'>Zabezpiecz swój system kilkoma kliknięciami.</p>"))

        btn_all = QPushButton("🚀 Włącz pełną ochronę (Rekomendowane)")
        btn_all.setStyleSheet("background-color: #0277bd; color: white; padding: 15px; border-radius: 8px; font-size: 16px; font-weight: bold;")
        btn_all.clicked.connect(self.enable_all)
        layout.addWidget(btn_all)

        self.restore_point_cb_quick = QCheckBox("🛡️ Utwórz Punkt Przywracania Systemu przed startem")
        self.restore_point_cb_quick.setChecked(True)
        self.restore_point_cb_quick.setStyleSheet("color: #81c784; font-weight: bold;")
        layout.addWidget(self.restore_point_cb_quick)
        
        layout.addWidget(QLabel("<hr style='background-color: #333; height: 1px; border: none;'>"))
        self.startup_cb = QCheckBox("🧹 Automatycznie czyść pliki TEMP przy starcie systemu")
        self.startup_cb.stateChanged.connect(self.toggle_startup_cleanup)
        layout.addWidget(self.startup_cb)
        layout.addStretch()
        self.tabs.addTab(tab, "🏠 Dashboard")

    def _init_manual_tab(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        
        content_widget = QWidget()
        layout = QVBoxLayout(content_widget)
        layout.setSpacing(15)

        self.restore_point_manual = QCheckBox("🛡️ Utwórz Punkt Przywracania przed wykonaniem")
        self.restore_point_manual.setChecked(True)
        self.restore_point_manual.setStyleSheet("color: #81c784; font-weight: bold; margin-bottom: 10px;")
        layout.addWidget(self.restore_point_manual)

        # Grupa: Czyszczenie
        g_clean = self._create_group("🧹 System & Prywatność", layout)
        self.clean_temp = QCheckBox("Usuń pliki tymczasowe (Temp + Prefetch)")
        self.disable_telemetry = QCheckBox("Wyłącz Telemetrię i zbieranie danych")
        self.disable_rdp = QCheckBox("Wyłącz Pulpit Zdalny (RDP)")
        self.disable_network_discovery = QCheckBox("Wyłącz odnajdywanie sieci")
        self._add_to_group(g_clean, [self.clean_temp, self.disable_telemetry, self.disable_rdp, self.disable_network_discovery])

        # Grupa: Defender
        g_def = self._create_group("🛡️ Windows Defender & Security", layout)
        self.update_defs = QCheckBox("Wymuś aktualizację sygnatur")
        self.pua_protection = QCheckBox("Włącz ochronę przed PUA")
        self.realtime_protection = QCheckBox("Włącz ochronę sieci (Network Protection)")
        self.cloud_protection = QCheckBox("Włącz ochronę w chmurze (Cloud Defense)")
        self._add_to_group(g_def, [self.update_defs, self.pua_protection, self.realtime_protection, self.cloud_protection])

        # Grupa: ASR
        g_asr = self._create_group("🎯 Reguły ASR (Attack Surface Reduction)", layout)
        self.asr_rules_checks = []
        asr_labels = [
            ("Blokuj .exe z poczty/webmail", "BE9BA2D9-53EA-4CDC-84E5-9B1EEEE46550"),
            ("Blokuj tworzenie procesów przez Office", "D4F940AB-401B-4EFC-AADC-3A22E3F7B9AA"),
            ("Zaawansowana ochrona przed Ransomware", "C1DB55AB-C21A-4637-BB3F-A12568109D35"),
            ("Blokuj zaciemnione skrypty (Obfuscated)", "5BEB7EFE-FD9A-4556-801D-275E5FFC04CC")
        ]
        for label, uid in asr_labels:
            cb = QCheckBox(label)
            cb.setProperty("asr_id", uid)
            self.asr_rules_checks.append(cb)
            g_asr.layout().addWidget(cb)

        # Grupa: Firewall
        g_fw = self._create_group("🧱 Firewall (Blokada wychodząca)", layout)
        self.fw_lolbins = QCheckBox("Blokuj LOLBins (mshta, regsvr32 itp.)")
        self.fw_powershell = QCheckBox("Blokuj PowerShell wychodzący")
        self._add_to_group(g_fw, [self.fw_lolbins, self.fw_powershell])

        btn_exec = QPushButton("⚡ Wykonaj zaznaczone akcje")
        btn_exec.setProperty("class", "action-btn")
        btn_exec.clicked.connect(self.execute_manual)
        layout.addWidget(btn_exec)

        scroll.setWidget(content_widget)
        self.tabs.addTab(scroll, "⚙️ Zaawansowane")

    def _create_group(self, title, parent_layout):
        group = QGroupBox(title)
        vbox = QVBoxLayout(group)
        parent_layout.addWidget(group)
        return group

    def _add_to_group(self, group, widgets):
        for w in widgets:
            group.layout().addWidget(w)

    def log(self, message):
        self.console.append(message)
        self.console.verticalScrollBar().setValue(self.console.verticalScrollBar().maximum())

    def toggle_startup_cleanup(self, state):
        if state == 2:
            success, msg = add_startup_cleanup()
            if success: self.log("✅ Harmonogram: Dodano czyszczenie.")
        else:
            remove_startup_cleanup()
            self.log("ℹ️ Harmonogram: Usunięto czyszczenie.")

    def lock_ui(self, locked):
        self.tabs.setEnabled(not locked)
        self.title_bar.btn_close.setEnabled(not locked)
        self.status_bar.setText("⏳ Przetwarzanie..." if locked else "✅ Gotowy")

    def enable_all(self):
        self.start_worker(all_mode=True, restore=self.restore_point_cb_quick.isChecked())

    def execute_manual(self):
        self.start_worker(all_mode=False, restore=self.restore_point_manual.isChecked())

    def start_worker(self, all_mode, restore):
        cmds = self._prepare_commands(all_mode)
        if not cmds:
            self.log("⚠️ Nie wybrano żadnych akcji.")
            return
        self.lock_ui(True)
        self.worker = WorkerThread(cmds, create_restore_point=restore)
        self.worker.log_signal.connect(self.log)
        self.worker.finished_signal.connect(self._on_worker_finished)
        self.worker.start()

    def _on_worker_finished(self):
        self.lock_ui(False)
        self.log("🏁 Zakończono.")
        QMessageBox.information(self, "Zakończono", "Operacje wykonane pomyślnie.")

    def _prepare_commands(self, all_mode):
        cmds = []
        if all_mode or self.clean_temp.isChecked():
            cmds.extend(['del /s /q C:\\Windows\\Temp\\*', 'del /s /q "%temp%\\*"'])
        if all_mode or self.disable_telemetry.isChecked():
            cmds.append('reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\DataCollection" /v AllowTelemetry /t REG_DWORD /d 0 /f')
        if all_mode or self.disable_rdp.isChecked():
            cmds.append('reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\Terminal Server" /v fDenyTSConnections /t REG_DWORD /d 1 /f')
        if all_mode or self.update_defs.isChecked():
            cmds.append('powershell.exe -command "Update-MpSignature"')
        if all_mode or self.pua_protection.isChecked():
            cmds.append('powershell.exe -command "Set-MpPreference -PUAProtection Enabled"')
        for cb in self.asr_rules_checks:
            if all_mode or cb.isChecked():
                uid = cb.property("asr_id")
                cmds.append(f'powershell.exe -command "Add-MpPreference -AttackSurfaceReductionRules_Ids {uid} -AttackSurfaceReductionRules_Actions Enabled"')
        return cmds

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    run_as_admin()
    window = VLMNDefenderApp()
    window.show()
    sys.exit(app.exec())