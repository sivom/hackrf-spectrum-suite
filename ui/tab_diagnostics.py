import tkinter as tk
from tkinter import ttk, messagebox
from ui.theme import color_btn, ACCENT_BLUE, ACCENT_GREEN, ACCENT_AMBER, ACCENT_PURPLE


class DiagnosticsTab(ttk.Frame):
    def __init__(self, parent, runner):
        super().__init__(parent, padding=10)
        self.runner = runner
        self._build_ui()

    def _build_ui(self):
        grp_info = ttk.LabelFrame(self, text="BOARD, CLOCKS & USB BUS DIAGNOSTICS", padding=10)
        grp_info.pack(fill="x", pady=5)

        color_btn(grp_info, "🔍 Run Full Board & Clock Diagnostics", self._run_diagnostics, bg=ACCENT_BLUE).pack(side="left", padx=5)
        color_btn(
            grp_info, "⚡ USB 20 MSPS Bandwidth Stress Test",
            lambda: self.runner.run_async(["hackrf_transfer.exe", "-r", "NUL", "-s", "20000000", "-n", "20000000"]),
            bg=ACCENT_PURPLE
        ).pack(side="left", padx=5)

        grp_hw = ttk.LabelFrame(self, text="HARDWARE & ANTENNA PORT CONTROLS", padding=10)
        grp_hw.pack(fill="x", pady=5)

        color_btn(
            grp_hw, "🛡 Bias-Tee OFF (Safe Default)",
            lambda: self.runner.run_async(["hackrf_biast.exe", "-b", "0"]),
            bg=ACCENT_GREEN
        ).pack(side="left", padx=5)

        color_btn(grp_hw, "⚠ Bias-Tee ON (3.3V Active LNA)", self._enable_biast, bg=ACCENT_AMBER, fg="#111827").pack(side="left", padx=5)

        color_btn(
            grp_hw, "📟 Read MAX2837 Reg 0",
            lambda: self.runner.run_async(["hackrf_debug.exe", "--max2837", "-n", "0", "-r"]),
            bg="#334155"
        ).pack(side="left", padx=5)

    def _run_diagnostics(self):
        self.runner.run_async(["hackrf_info.exe"], on_complete=lambda:
            self.runner.run_async(["hackrf_clock.exe", "-a"], on_complete=lambda:
                self.runner.run_async(["hackrf_operacake.exe", "-l"])
            )
        )

    def _enable_biast(self):
        if messagebox.askyesno("Confirm Bias-Tee", "Enable 3.3V DC on ANT port? Ensure antenna is not DC-shorted."):
            self.runner.run_async(["hackrf_biast.exe", "-b", "1"])
