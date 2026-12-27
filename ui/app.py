import subprocess
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from core.runner import HackRFRunner
from core.player import WavPlayer
from ui.theme import (
    apply_theme, color_btn, BG_DARK, BG_PANEL, BG_INPUT, FG_TEXT,
    ACCENT_CYAN, ACCENT_GREEN, ACCENT_AMBER, ACCENT_RED, ACCENT_BLUE,
    ACCENT_PURPLE, TROUGH_DARK
)
from ui.tab_diagnostics import DiagnosticsTab
from ui.tab_scanner import ScannerTab
from ui.tab_capture import CaptureTab
from ui.tab_audio import AudioTab
from ui.tab_airband import AirbandTab
from ui.tab_recorder import RecorderTab


class HackRFSuiteApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("HackRF One Modular Control & Spectrum Suite (Safe Mode: -a 0)")
        self.geometry("1060x820")
        apply_theme(self)

        self.vol_var = tk.DoubleVar(value=0.75)
        self.squelch_var = tk.DoubleVar(value=-55.0)
        self.lna_var = tk.IntVar(value=32)
        self.vga_var = tk.IntVar(value=32)
        self.global_status_var = tk.StringVar(value="IDLE | SAFE MODE (-a 0)")

        self.runner = HackRFRunner(self._append_log)
        self.wav_player = WavPlayer(lambda: self.vol_var.get(), self._append_log)

        self._build_global_bar()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_global_bar(self):
        bar = ttk.LabelFrame(self, text="MASTER CONTROLS (ALWAYS ACTIVE ACROSS ALL TABS)", padding=6)
        bar.pack(fill="x", padx=8, pady=(6, 2))

        color_btn(bar, "⏸ Pause / Resume", self.wav_player.pause_toggle, bg=ACCENT_AMBER).pack(side="left", padx=3)
        color_btn(bar, "■ Stop Audio", self._stop_audio_only, bg=ACCENT_RED).pack(side="left", padx=3)
        color_btn(bar, "🛑 Stop Scan & Unlock USB", self._stop_all, bg=ACCENT_RED).pack(side="left", padx=3)

        ttk.Label(bar, text="Vol:", foreground=ACCENT_GREEN, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(8, 2))
        tk.Scale(
            bar, from_=0.0, to=1.5, resolution=0.05, orient="horizontal",
            variable=self.vol_var, length=100,
            bg=ACCENT_GREEN,              # Always-visible Sage Green slider thumb
            fg=FG_TEXT,
            troughcolor=TROUGH_DARK,      # Deep slate track
            activebackground=ACCENT_CYAN, # Soft ice-blue highlight when dragging
            bd=0, relief="flat", highlightthickness=0, showvalue=False
        ).pack(side="left", padx=2)

        ttk.Label(bar, text="Squelch (dB):", foreground=ACCENT_AMBER, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(10, 2))
        ttk.Spinbox(bar, from_=-95.0, to=0.0, increment=2.0, textvariable=self.squelch_var, width=6).pack(side="left", padx=2)

        ttk.Label(bar, text="LNA:", foreground=ACCENT_CYAN, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(8, 2))
        ttk.Spinbox(bar, from_=0, to=40, increment=8, textvariable=self.lna_var, width=4).pack(side="left", padx=2)

        ttk.Label(bar, text="VGA:", foreground=ACCENT_PURPLE, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(6, 2))
        ttk.Spinbox(bar, from_=0, to=62, increment=2, textvariable=self.vga_var, width=4).pack(side="left", padx=2)

        tk.Label(
            bar, textvariable=self.global_status_var, bg=TROUGH_DARK, fg=ACCENT_CYAN,
            font=("Consolas", 10, "bold"), padx=10, pady=3
        ).pack(side="right", padx=6)

    def _build_ui(self):
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=4)

        shared = {
            "vol": self.vol_var,
            "squelch": self.squelch_var,
            "lna": self.lna_var,
            "vga": self.vga_var,
            "status": self.global_status_var,
            "player": self.wav_player,
        }

        self.audio_tab = AudioTab(self.notebook, self.runner, shared=shared)
        self.airband_tab = AirbandTab(self.notebook, self.runner, on_play_voice=self._play_from_airband, shared=shared)
        self.recorder_tab = RecorderTab(self.notebook, self.runner, on_before_start=self._stop_streams_only, shared=shared)
        self.scanner_tab = ScannerTab(
            self.notebook, self.runner,
            on_play_freq=self._play_from_scanner,
            on_before_sweep=self._stop_streams_only,
            shared=shared
        )
        self.capture_tab = CaptureTab(self.notebook, self.runner)
        self.diag_tab = DiagnosticsTab(self.notebook, self.runner)

        self.notebook.add(self.scanner_tab, text="Spectrum Scanner & Plot")
        self.notebook.add(self.audio_tab, text="Live Audio Receiver")
        self.notebook.add(self.airband_tab, text="Airband & ADS-B Radar")
        self.notebook.add(self.recorder_tab, text="Auto-Capture & Callsign Log")
        self.notebook.add(self.capture_tab, text="IQ Capture & DSP")
        self.notebook.add(self.diag_tab, text="Board Diagnostics & Controls")

        log_frame = ttk.LabelFrame(self, text="COMMAND & TELEMETRY OUTPUT", padding=6)
        log_frame.pack(fill="both", expand=False, padx=8, pady=(2, 6))

        btn_bar = tk.Frame(log_frame, bg=BG_PANEL)
        btn_bar.pack(fill="x", pady=(0, 4))
        color_btn(btn_bar, "Clear Log", lambda: self.log_box.delete("1.0", tk.END), bg=BG_INPUT, fg=FG_TEXT).pack(side="left", padx=2)

        self.log_box = ScrolledText(
            log_frame, height=7, font=("Consolas", 9),
            bg=TROUGH_DARK, fg=ACCENT_CYAN, insertbackground=ACCENT_CYAN, relief="flat"
        )
        self.log_box.pack(fill="both", expand=True)

    def _release_usb_locks(self):
        for exe in ("hackrf_transfer.exe", "hackrf_sweep.exe"):
            subprocess.run(["taskkill", "/F", "/IM", exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _stop_audio_only(self):
        self.wav_player.stop()
        self.audio_tab.stop_audio()
        self.global_status_var.set("AUDIO STOPPED")

    def _stop_streams_only(self):
        was_running = self.audio_tab.running or self.airband_tab.running or self.recorder_tab.running
        self.wav_player.stop()
        self.audio_tab.stop_audio()
        self.airband_tab.stop_adsb()
        self.recorder_tab.stop_hunt()
        self._release_usb_locks()
        return was_running

    def _play_from_scanner(self, freq_mhz):
        self._stop_streams_only()
        self.after(200, lambda: self.audio_tab.tune_and_play(freq_mhz))

    def _play_from_airband(self, freq_mhz, mode):
        self._stop_streams_only()
        self.after(200, lambda: self.audio_tab.tune_and_play(freq_mhz, mode))

    def _stop_all(self):
        self.runner.stop()
        self._stop_streams_only()
        self.global_status_var.set("STOPPED | USB UNLOCKED")
        self.runner.log("[USB] All HackRF processes stopped and USB handle released.")

    def _on_close(self):
        self._stop_all()
        self.destroy()

    def _append_log(self, text):
        self.after(0, self._write_log, text)

    def _write_log(self, text):
        self.log_box.insert(tk.END, text + "\n")
        self.log_box.see(tk.END)
