import os
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog
from core.config import SAFE_AMP
from core.dsp import analyze_iq_file
from ui.theme import color_btn, ACCENT_RED, ACCENT_PURPLE


class CaptureTab(ttk.Frame):
    def __init__(self, parent, runner):
        super().__init__(parent, padding=10)
        self.runner = runner
        self._build_ui()

    def _build_ui(self):
        rec = ttk.LabelFrame(self, text="RAW IQ CAPTURE (SIGNED 8-BIT COMPLEX)", padding=10)
        rec.pack(fill="x", pady=5)

        ttk.Label(rec, text="Center Freq (MHz):", foreground="#38bdf8", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, padx=4, sticky="w")
        self.freq_var = tk.StringVar(value="104.3")
        ttk.Entry(rec, textvariable=self.freq_var, width=10, font=("Consolas", 10, "bold")).grid(row=0, column=1, padx=4)

        ttk.Label(rec, text="Sample Rate (MSPS):").grid(row=0, column=2, padx=4)
        self.sr_var = tk.StringVar(value="2")
        ttk.Entry(rec, textvariable=self.sr_var, width=6, font=("Consolas", 10)).grid(row=0, column=3, padx=4)

        ttk.Label(rec, text="Duration (sec):").grid(row=0, column=4, padx=4)
        self.dur_var = tk.StringVar(value="3")
        ttk.Entry(rec, textvariable=self.dur_var, width=6, font=("Consolas", 10)).grid(row=0, column=5, padx=4)

        ttk.Label(rec, text="LNA / VGA:").grid(row=0, column=6, padx=4)
        self.lna_var = tk.IntVar(value=32)
        self.vga_var = tk.IntVar(value=32)
        ttk.Spinbox(rec, from_=0, to=40, increment=8, textvariable=self.lna_var, width=5).grid(row=0, column=7, padx=2)
        ttk.Spinbox(rec, from_=0, to=62, increment=2, textvariable=self.vga_var, width=5).grid(row=0, column=8, padx=2)

        color_btn(rec, "⏺ Record .IQ File", self._record, bg=ACCENT_RED).grid(row=0, column=9, padx=8)

        ana = ttk.LabelFrame(self, text="IQ FILE POWER & CLIPPING ANALYZER", padding=10)
        ana.pack(fill="x", pady=5)

        color_btn(ana, "📊 Select & Analyze .IQ File", self._analyze_file, bg=ACCENT_PURPLE).pack(side="left", padx=5)

    def _record(self):
        freq_mhz = float(self.freq_var.get())
        sr_msps = float(self.sr_var.get())
        dur = float(self.dur_var.get())

        freq_hz = str(int(freq_mhz * 1_000_000))
        sr_hz = int(sr_msps * 1_000_000)
        num_samples = str(int(sr_hz * dur))
        fname = f"iq_{freq_mhz}MHz_{int(sr_msps)}MSPS_{datetime.now().strftime('%H%M%S')}.iq"

        cmd = [
            "hackrf_transfer.exe",
            "-r", fname,
            "-f", freq_hz,
            "-s", str(sr_hz),
            "-n", num_samples,
            "-a", SAFE_AMP,
            "-l", str(self.lna_var.get()),
            "-g", str(self.vga_var.get()),
        ]
        self.runner.run_async(cmd)

    def _analyze_file(self):
        path = filedialog.askopenfilename(filetypes=[("IQ Files", "*.iq"), ("All Files", "*.*")])
        if not path:
            return
        stats = analyze_iq_file(path)
        if not stats:
            self.runner.log("[ERROR] Unable to read IQ samples.")
            return
        self.runner.log(f"\n[IQ ANALYSIS] {os.path.basename(path)}")
        self.runner.log(f"  Samples Analyzed : {stats['samples']:,}")
        self.runner.log(f"  Average Power    : {stats['power_dbfs']:.2f} dBFS")
        self.runner.log(f"  Peak Amplitude   : {stats['peak_mag']:.3f} (1.000 = ADC Clipping)")
