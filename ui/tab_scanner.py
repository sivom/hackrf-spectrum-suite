import os
import tkinter as tk
from tkinter import ttk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from core.config import BAND_PRESETS, SAFE_AMP
from core.dsp import parse_sweep_csv, find_all_peaks
from ui.theme import (
    color_btn, BG_PANEL, FG_TEXT, FG_MUTED,
    ACCENT_CYAN, ACCENT_GREEN, ACCENT_AMBER, ACCENT_RED, ACCENT_BLUE
)


class ScannerTab(ttk.Frame):
    def __init__(self, parent, runner, on_play_freq=None, on_before_sweep=None, shared=None):
        super().__init__(parent, padding=10)
        self.runner = runner
        self.on_play_freq = on_play_freq
        self.on_before_sweep = on_before_sweep
        self.shared = shared or {}
        self.lna_var = self.shared.get("lna", tk.IntVar(value=32))
        self.vga_var = self.shared.get("vga", tk.IntVar(value=32))
        self.temp_csv = "latest_sweep.csv"
        self.dropdown_freq_map = {}
        self._build_ui()

    def _build_ui(self):
        ctrl = ttk.LabelFrame(self, text="SPECTRUM SWEEP CONTROLS (SAFE MODE: AMP OFF)", padding=8)
        ctrl.pack(fill="x", pady=4)

        ttk.Label(ctrl, text="Band Preset:", foreground=ACCENT_CYAN, font=("Segoe UI", 9, "bold")).grid(row=0, column=0, padx=4, sticky="w")
        self.preset_var = tk.StringVar(value=list(BAND_PRESETS.keys())[0])
        preset_cb = ttk.Combobox(ctrl, textvariable=self.preset_var, values=list(BAND_PRESETS.keys()), width=36, state="readonly")
        preset_cb.grid(row=0, column=1, padx=4)
        preset_cb.bind("<<ComboboxSelected>>", self._apply_preset)

        ttk.Label(ctrl, text="Start (MHz):", foreground=ACCENT_AMBER).grid(row=0, column=2, padx=4)
        self.start_var = tk.StringVar(value="88")
        ttk.Entry(ctrl, textvariable=self.start_var, width=8, font=("Consolas", 10, "bold")).grid(row=0, column=3, padx=2)

        ttk.Label(ctrl, text="Stop (MHz):", foreground=ACCENT_AMBER).grid(row=0, column=4, padx=4)
        self.stop_var = tk.StringVar(value="108")
        ttk.Entry(ctrl, textvariable=self.stop_var, width=8, font=("Consolas", 10, "bold")).grid(row=0, column=5, padx=2)

        ttk.Label(ctrl, text="Bin (Hz):").grid(row=0, column=6, padx=4)
        self.bin_var = tk.StringVar(value="50000")
        ttk.Entry(ctrl, textvariable=self.bin_var, width=9, font=("Consolas", 10)).grid(row=0, column=7, padx=2)

        color_btn(ctrl, "📡 Run Single Sweep & Plot", self._run_sweep, bg=ACCENT_BLUE).grid(row=0, column=8, padx=8)

        peaks_frame = ttk.LabelFrame(self, text="CAPTURED FREQUENCIES IN BAND (SELECT FROM DROPDOWN OR CLICK GRAPH TO PLAY)", padding=6)
        peaks_frame.pack(fill="x", pady=4)

        ttk.Label(peaks_frame, text="Detected Signals:", foreground=ACCENT_GREEN, font=("Segoe UI", 9, "bold")).pack(side="left", padx=4)
        self.captured_var = tk.StringVar(value="Run a sweep to populate all active frequencies...")
        self.captured_cb = ttk.Combobox(peaks_frame, textvariable=self.captured_var, width=54, state="readonly", font=("Consolas", 9, "bold"))
        self.captured_cb.pack(side="left", padx=6)
        self.captured_cb.bind("<<ComboboxSelected>>", self._on_dropdown_select)

        color_btn(peaks_frame, "▶ Play Selected Station", self._on_dropdown_select, bg=ACCENT_GREEN).pack(side="left", padx=6)

        self.fig = Figure(figsize=(8, 3.1), dpi=100, facecolor=BG_PANEL)
        self.ax = self.fig.add_subplot(111)
        self._style_axes("Spectrum Power (dB) — Click any peak to play")
        self.fig.tight_layout()

        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, pady=4)
        self.canvas.mpl_connect("button_press_event", self._on_chart_click)

    def _style_axes(self, title):
        self.ax.set_facecolor("#191c24")
        self.ax.set_title(title, color=ACCENT_CYAN, fontsize=10, fontweight="bold")
        self.ax.set_xlabel("Frequency (MHz)", color=FG_TEXT, fontsize=9)
        self.ax.set_ylabel("Power (dB)", color=FG_TEXT, fontsize=9)
        self.ax.tick_params(colors=FG_MUTED, labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_color("#3b4252")
        self.ax.grid(True, color="#262b36", linestyle="--", linewidth=0.7)

    def _apply_preset(self, _event=None):
        start, stop, bw = BAND_PRESETS[self.preset_var.get()]
        self.start_var.set(start)
        self.stop_var.set(stop)
        self.bin_var.set(bw)

    def _run_sweep(self):
        was_streaming = self.on_before_sweep() if self.on_before_sweep else False
        delay_ms = 300 if was_streaming else 0
        self.after(delay_ms, self._execute_sweep_cmd)

    def _execute_sweep_cmd(self):
        if os.path.exists(self.temp_csv):
            os.remove(self.temp_csv)
        freq_range = f"{self.start_var.get()}:{self.stop_var.get()}"
        cmd = [
            "hackrf_sweep.exe",
            "-f", freq_range,
            "-w", self.bin_var.get(),
            "-a", SAFE_AMP,
            "-l", str(self.lna_var.get()),
            "-g", str(self.vga_var.get()),
            "-1",
            "-r", self.temp_csv
        ]
        self.runner.run_async(cmd, on_complete=lambda: self.after(0, self._update_plot))

    def _snap_channel(self, freq_mhz):
        if 87.5 <= freq_mhz <= 108.0:
            return round((round((freq_mhz - 88.1) / 0.2) * 0.2) + 88.1, 1)
        return round(freq_mhz, 3)

    def _on_dropdown_select(self, _event=None):
        label = self.captured_var.get()
        freq = self.dropdown_freq_map.get(label)
        if freq is not None and self.on_play_freq:
            self.on_play_freq(freq)

    def _on_chart_click(self, event):
        if event.inaxes != self.ax or event.xdata is None:
            return
        target_freq = self._snap_channel(float(event.xdata))
        if self.on_play_freq:
            self.on_play_freq(target_freq)

    def _update_plot(self):
        if not os.path.exists(self.temp_csv):
            return
        freqs, powers = parse_sweep_csv(self.temp_csv)
        if len(freqs) == 0:
            self.runner.log("[WARN] No sweep data parsed.")
            return

        self.ax.clear()
        self.ax.plot(freqs, powers, color=ACCENT_CYAN, linewidth=1.2)
        self.ax.fill_between(freqs, powers, powers.min(), color=ACCENT_BLUE, alpha=0.22)
        self._style_axes(f"Sweep: {self.start_var.get()} - {self.stop_var.get()} MHz (Click any peak or use dropdown to play)")
        self.fig.tight_layout()

        peaks = find_all_peaks(freqs, powers, prominence_db=5.0, max_peaks=150)
        self.dropdown_freq_map.clear()
        dropdown_items = []
        seen_freqs = set()

        self.runner.log(f"\n[CAPTURED {len(peaks)} PEAKS IN {self.start_var.get()}-{self.stop_var.get()} MHz]")
        for f_mhz, p_db in peaks:
            snapped = self._snap_channel(f_mhz)
            if snapped in seen_freqs:
                continue
            seen_freqs.add(snapped)
            self.ax.plot(f_mhz, p_db, "o", color=ACCENT_RED, markersize=4.5)
            label = f"{snapped:8.3f} MHz  |  Peak: {p_db:6.2f} dB  (raw {f_mhz:.3f} MHz)"
            self.dropdown_freq_map[label] = snapped
            dropdown_items.append(label)

        if dropdown_items:
            self.captured_cb["values"] = dropdown_items
            self.captured_var.set(dropdown_items[0])
            self.runner.log(f"Loaded {len(dropdown_items)} unique frequencies into dropdown.")
        else:
            self.captured_cb["values"] = []
            self.captured_var.set("No strong peaks detected — try raising LNA/VGA or adjusting antenna.")

        self.canvas.draw()
