import subprocess
import threading
import tkinter as tk
from tkinter import ttk
import sounddevice as sd
from core.config import SAFE_AMP
from core.audio_dsp import AudioDemodulator
from ui.theme import color_btn, BG_PANEL, ACCENT_CYAN, ACCENT_GREEN, ACCENT_RED, ACCENT_PURPLE


class AudioTab(ttk.Frame):
    def __init__(self, parent, runner, shared=None):
        super().__init__(parent, padding=10)
        self.runner = runner
        self.shared = shared or {}
        self.vol_var = self.shared.get("vol", tk.DoubleVar(value=0.75))
        self.squelch_var = self.shared.get("squelch", tk.DoubleVar(value=-55.0))
        self.lna_var = self.shared.get("lna", tk.IntVar(value=32))
        self.vga_var = self.shared.get("vga", tk.IntVar(value=32))
        self.status_var = self.shared.get("status", tk.StringVar(value="Idle"))

        self.proc = None
        self.running = False
        self.afc_offset_hz = 0.0
        self.auto_tune_requested = False
        self._build_ui()

    def _build_ui(self):
        ctrl = ttk.LabelFrame(self, text="LIVE AUDIO DEMODULATOR & MICRO-STEP AUTO-TUNER", padding=10)
        ctrl.pack(fill="x", pady=5)

        ttk.Label(ctrl, text="Frequency (MHz):", foreground=ACCENT_CYAN, font=("Segoe UI", 10, "bold")).grid(row=0, column=0, padx=4, sticky="w")
        self.freq_var = tk.StringVar(value="104.3")
        freq_entry = tk.Entry(
            ctrl, textvariable=self.freq_var, width=11, bg="#0f172a", fg="#34d399",
            insertbackground="#34d399", font=("Consolas", 13, "bold"), relief="flat", justify="center"
        )
        freq_entry.grid(row=0, column=1, padx=6, pady=4)
        freq_entry.bind("<Return>", lambda _e: self.tune_and_play(self.freq_var.get()))

        nudge_frame = ttk.Frame(ctrl)
        nudge_frame.grid(row=0, column=2, columnspan=2, padx=4)
        for step, label in [(-0.2, "-0.2"), (-0.01, "-10k"), (+0.01, "+10k"), (+0.2, "+0.2")]:
            color_btn(nudge_frame, label, lambda s=step: self._nudge_freq(s), bg="#334155", width=5).pack(side="left", padx=2)

        ttk.Label(ctrl, text="Channel Mode:", foreground="#fbbf24", font=("Segoe UI", 9, "bold")).grid(row=0, column=4, padx=6, sticky="e")
        self.mode_var = tk.StringVar(value="WFM (Broadcast FM)")
        mode_cb = ttk.Combobox(
            ctrl, textvariable=self.mode_var,
            values=["WFM (Broadcast FM)", "NFM (Weather / Ham)", "AM (Airband)"],
            width=20, state="readonly", font=("Segoe UI", 9, "bold")
        )
        mode_cb.grid(row=0, column=5, padx=4)
        mode_cb.bind("<<ComboboxSelected>>", lambda _e: self.tune_and_play(self.freq_var.get()) if self.running else None)

        self.noise_strip_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(ctrl, text="Strip Static Hiss (DSP Filter)", variable=self.noise_strip_var).grid(row=1, column=0, columnspan=2, padx=4, pady=8, sticky="w")

        color_btn(ctrl, "🎯 Auto-Tune Micro-Step Lock", self._trigger_auto_tune, bg=ACCENT_PURPLE).grid(row=1, column=2, columnspan=2, padx=4)

        self.btn_start = color_btn(ctrl, "▶ Listen Live", self.start_audio, bg=ACCENT_GREEN)
        self.btn_start.grid(row=1, column=4, padx=4, sticky="ew")

        self.btn_stop = color_btn(ctrl, "■ Stop Audio", self.stop_audio, bg=ACCENT_RED, state="disabled")
        self.btn_stop.grid(row=1, column=5, padx=4, sticky="ew")

        quick = ttk.LabelFrame(self, text="QUICK TUNE PRESETS (NYC / NORTH JERSEY)", padding=10)
        quick.pack(fill="x", pady=5)
        presets = [
            ("Q104.3 Rock (104.3)", "104.3", "WFM (Broadcast FM)", "#0284c7"),
            ("Z100 Pop (100.3)", "100.3", "WFM (Broadcast FM)", "#0284c7"),
            ("WNYC News (93.9)", "93.9", "WFM (Broadcast FM)", "#0284c7"),
            ("Lite FM (106.7)", "106.7", "WFM (Broadcast FM)", "#0284c7"),
            ("NOAA Weather (162.55)", "162.55", "NFM (Weather / Ham)", "#0d9488"),
            ("Teterboro ATIS (132.85)", "132.85", "AM (Airband)", "#d97706"),
        ]
        for idx, (label, freq, mode, btn_bg) in enumerate(presets):
            color_btn(quick, label, lambda f=freq, m=mode: self.tune_and_play(f, m), bg=btn_bg).grid(
                row=idx // 3, column=idx % 3, padx=5, pady=4, sticky="ew"
            )

    def _trigger_auto_tune(self):
        self.auto_tune_requested = True
        if not self.running:
            self.start_audio()

    def _nudge_freq(self, delta_mhz):
        try:
            self.tune_and_play(round(float(self.freq_var.get()) + delta_mhz, 4), self.mode_var.get())
        except ValueError:
            pass

    def _infer_mode(self, freq_mhz):
        f = float(freq_mhz)
        if 87.5 <= f <= 108.0:
            return "WFM (Broadcast FM)"
        return "AM (Airband)" if 108.0 < f <= 137.0 else "NFM (Weather / Ham)"

    def tune_and_play(self, freq_mhz, mode=None):
        try:
            clean_freq = f"{float(freq_mhz):.4f}".rstrip("0").rstrip(".")
        except ValueError:
            return
        self.freq_var.set(clean_freq)
        self.mode_var.set(mode if mode else self._infer_mode(clean_freq))
        self.afc_offset_hz = 0.0
        self.auto_tune_requested = True
        if self.running:
            self.stop_audio()
            self.after(250, self.start_audio)
        else:
            self.start_audio()

    def start_audio(self):
        if self.running:
            return
        self.running = True
        self.auto_tune_requested = True
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        threading.Thread(target=self._audio_worker, daemon=True).start()

    def stop_audio(self):
        self.running = False
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")

    def _audio_worker(self):
        base_mhz = float(self.freq_var.get())
        mode = self.mode_var.get()
        hw_offset = 250_000
        chunk = 100_000
        demod = AudioDemodulator(mode, hw_offset_hz=hw_offset, chunk_samples=chunk)

        cmd = [
            "hackrf_transfer.exe", "-r", "-",
            "-f", str(int(base_mhz * 1_000_000) - hw_offset),
            "-s", "2000000", "-a", SAFE_AMP,
            "-l", str(self.lna_var.get()), "-g", str(self.vga_var.get()),
        ]
        self.runner.log(f"\n[AUDIO] Streaming {base_mhz} MHz ({mode})...")

        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            with sd.OutputStream(samplerate=demod.fs_audio, channels=1, dtype="float32") as stream:
                while self.running:
                    raw = self.proc.stdout.read(chunk * 2)
                    if len(raw) < chunk * 2:
                        break
                    run_afc = self.auto_tune_requested
                    self.auto_tune_requested = False
                    audio, sig_db, new_afc = demod.process(
                        raw, self.afc_offset_hz, self.squelch_var.get(),
                        self.noise_strip_var.get(), self.vol_var.get(), run_afc
                    )
                    if run_afc and new_afc != 0.0:
                        self.afc_offset_hz = new_afc
                        self.runner.log(f"[AFC LOCK] Shifted {new_afc/1000:+.1f} kHz -> {base_mhz + new_afc/1e6:.4f} MHz")
                    locked_f = base_mhz + self.afc_offset_hz / 1e6
                    self.after(0, self.status_var.set, f"RX {locked_f:.4f} MHz | SIG: {sig_db:.1f} dB")
                    stream.write(audio)
        except Exception as e:
            self.runner.log(f"[AUDIO ERROR] {e}")
        finally:
            self.running = False
            self.after(0, lambda: self.btn_start.config(state="normal"))
            self.after(0, lambda: self.btn_stop.config(state="disabled"))
