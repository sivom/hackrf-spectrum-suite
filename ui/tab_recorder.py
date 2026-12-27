import os
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk
import numpy as np
from core.config import SAFE_AMP
from core.audio_dsp import AudioDemodulator
from core.recorder_io import CaptureStore
from ui.theme import (
    color_btn, style_treeview_rows,
    ACCENT_CYAN, ACCENT_GREEN, ACCENT_AMBER, ACCENT_RED, ACCENT_BLUE, ACCENT_PURPLE
)

SCAN_LIST_PRESETS = [
    "132.85, 119.50, 118.30, 127.60",           # NY / NJ Metro Airband Mix (TEB + EWR + NY App)
    "132.85, 119.50, 125.70, 121.90",           # Teterboro (TEB) ATIS / Tower / Ground
    "118.30, 127.85, 119.20, 121.80",           # Newark (EWR) Tower / Ground / Approach
    "118.70, 132.40, 126.05, 121.70",           # LaGuardia (LGA) Tower / Ground / Approach
    "119.10, 123.90, 125.25, 121.90",           # JFK Tower / Ground / Approach
    "162.55, 162.40, 162.475",                  # NOAA Weather Radio (NYC / NJ)
    "146.52, 146.94, 446.00",                   # 2m / 70cm Ham Calling & Repeaters
]

PRESET_TO_CALLSIGN = {
    "132.85, 119.50, 118.30, 127.60": "AUTO-DETECT",
    "132.85, 119.50, 125.70, 121.90": "TEB-ATC",
    "118.30, 127.85, 119.20, 121.80": "EWR-ATC",
    "118.70, 132.40, 126.05, 121.70": "LGA-ATC",
    "119.10, 123.90, 125.25, 121.90": "JFK-ATC",
    "162.55, 162.40, 162.475": "NOAA-WX",
    "146.52, 146.94, 446.00": "HAM-2M",
}

CALLSIGN_TO_PRESET = {
    "AUTO-DETECT": "132.85, 119.50, 118.30, 127.60",
    "TEB-ATC": "132.85, 119.50, 125.70, 121.90",
    "EWR-ATC": "118.30, 127.85, 119.20, 121.80",
    "LGA-ATC": "118.70, 132.40, 126.05, 121.70",
    "JFK-ATC": "119.10, 123.90, 125.25, 121.90",
    "NOAA-WX": "162.55, 162.40, 162.475",
    "HAM-2M": "146.52, 146.94, 446.00",
}

FREQ_TO_FACILITY = {
    132.85: "TEB-ATIS",
    119.50: "TEB-TWR",
    125.70: "TEB-TWR",
    121.90: "TEB-GND",
    118.30: "EWR-TWR",
    127.85: "EWR-TWR",
    119.20: "EWR-APP",
    121.80: "EWR-GND",
    118.70: "LGA-TWR",
    132.40: "LGA-TWR",
    126.05: "LGA-APP",
    121.70: "LGA-GND",
    119.10: "JFK-TWR",
    123.90: "JFK-TWR",
    125.25: "JFK-APP",
    127.60: "NY-APPROACH",
    162.55: "NOAA-WX",
    162.40: "NOAA-WX",
    162.475: "NOAA-WX",
    146.52: "HAM-2M",
    146.94: "HAM-2M",
    446.00: "HAM-70CM",
}

CALLSIGN_PRESETS = [
    "AUTO-DETECT",
    "TEB-ATC",
    "TEB-TWR",
    "TEB-ATIS",
    "EWR-ATC",
    "EWR-TWR",
    "LGA-ATC",
    "JFK-ATC",
    "NY-APPROACH",
    "NOAA-WX",
    "HAM-2M",
    "UNIDENTIFIED",
]

class RecorderTab(ttk.Frame):
    def __init__(self, parent, runner, on_before_start=None, shared=None):
        super().__init__(parent, padding=10)
        self.runner = runner
        self.on_before_start = on_before_start
        self.shared = shared or {}
        self.squelch_var = self.shared.get("squelch", tk.DoubleVar(value=-45.0))
        self.lna_var = self.shared.get("lna", tk.IntVar(value=32))
        self.vga_var = self.shared.get("vga", tk.IntVar(value=32))
        self.status_var = self.shared.get("status", tk.StringVar(value="Idle"))
        self.wav_player = self.shared.get("player")

        self.running = False
        self.proc = None
        self.store = CaptureStore("captures")
        self._build_ui()
        self._refresh_table()

    def _build_ui(self):
        top = ttk.LabelFrame(self, text="ACTIVE SIGNAL SCANNER & CONVERSATION AUTO-RECORDER (USES MASTER SQUELCH & GAINS)", padding=8)
        top.pack(fill="x", pady=4)

        ttk.Label(top, text="Scan List (MHz):", foreground=ACCENT_CYAN, font=("Segoe UI", 9, "bold")).grid(row=0, column=0, padx=4, sticky="w")
        self.freqs_var = tk.StringVar(value=SCAN_LIST_PRESETS[0])
        self.freqs_cb = ttk.Combobox(
            top, textvariable=self.freqs_var, values=SCAN_LIST_PRESETS,
            width=36, font=("Consolas", 9, "bold"), state="normal"
        )
        self.freqs_cb.grid(row=0, column=1, columnspan=2, padx=4, sticky="w")
        self.freqs_cb.bind("<<ComboboxSelected>>", self._on_scan_preset_selected)

        ttk.Label(top, text="Callsign / Tag:", foreground=ACCENT_AMBER, font=("Segoe UI", 9, "bold")).grid(row=0, column=3, padx=4, sticky="e")
        self.callsign_var = tk.StringVar(value="AUTO-DETECT")
        self.callsign_cb = ttk.Combobox(
            top, textvariable=self.callsign_var, values=CALLSIGN_PRESETS,
            width=18, font=("Consolas", 9, "bold"), state="normal",
            postcommand=self._sync_adsb_dropdowns
        )
        self.callsign_cb.grid(row=0, column=4, padx=4)
        self.callsign_cb.bind("<<ComboboxSelected>>", self._on_callsign_selected)

        self.btn_start = color_btn(top, "▶ Start Active Hunt & Record", self.start_hunt, bg=ACCENT_GREEN)
        self.btn_start.grid(row=0, column=5, padx=6)

        self.btn_stop = color_btn(top, "■ Stop Hunt", self.stop_hunt, bg=ACCENT_RED, state="disabled")
        self.btn_stop.grid(row=0, column=6, padx=4)

        flt = ttk.LabelFrame(self, text="RECORDED CONVERSATIONS & CALLSIGN TRACKER (SYNCS WITH ADS-B RADAR AIRCRAFT)", padding=8)
        flt.pack(fill="both", expand=True, pady=5)

        bar = ttk.Frame(flt)
        bar.pack(fill="x", pady=4)

        ttk.Label(bar, text="Filter by Callsign:", foreground=ACCENT_GREEN, font=("Segoe UI", 9, "bold")).pack(side="left", padx=4)
        self.filter_var = tk.StringVar(value="ALL")
        self.filter_cb = ttk.Combobox(
            bar, textvariable=self.filter_var, width=20, state="readonly",
            postcommand=self._sync_adsb_dropdowns
        )
        self.filter_cb.pack(side="left", padx=4)
        self.filter_cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_table())

        ttk.Label(bar, text="Assign Selected Row Callsign:").pack(side="left", padx=(14, 4))
        self.assign_var = tk.StringVar(value="")
        self.assign_cb = ttk.Combobox(
            bar, textvariable=self.assign_var, values=CALLSIGN_PRESETS,
            width=18, font=("Consolas", 9, "bold"), state="normal",
            postcommand=self._sync_adsb_dropdowns
        )
        self.assign_cb.pack(side="left", padx=4)
        color_btn(bar, "Save Callsign", self._assign_callsign, bg=ACCENT_PURPLE).pack(side="left", padx=4)

        color_btn(bar, "▶ Play Selected Recording", self._play_selected, bg=ACCENT_BLUE).pack(side="right", padx=6)

        cols = ("timestamp", "callsign", "freq", "mode", "peak_db", "duration", "file")
        self.tree = ttk.Treeview(flt, columns=cols, show="headings", height=10)
        style_treeview_rows(self.tree)
        headers = {
            "timestamp": ("Timestamp", 145),
            "callsign": ("Callsign / ID", 145),
            "freq": ("Freq (MHz)", 90),
            "mode": ("Mode", 110),
            "peak_db": ("Peak (dB)", 80),
            "duration": ("Duration", 75),
            "file": ("Saved Audio File", 250),
        }
        for col, (title, width) in headers.items():
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="center")
        self.tree.pack(fill="both", expand=True, pady=4)
    def _get_live_adsb_aircraft(self):
        """Returns recently tracked ADS-B aircraft with valid flight callsigns."""
        tracker = self.shared.get("adsb_tracker")
        if not tracker or not hasattr(tracker, "aircraft"):
            return []
        now = time.time()
        valid = []
        for p in tracker.aircraft.values():
            cs = str(p.get("callsign", "")).strip()
            if cs and cs.lower() not in ("unknown", "n/a", "none", "---", ""):
                if now - p.get("last_seen", 0) <= 600:
                    valid.append(p)
        valid.sort(key=lambda x: x.get("last_seen", 0), reverse=True)
        return valid

    def _sync_adsb_dropdowns(self):
        recorded_tags = {r["callsign"] for r in self.store.records}
        adsb_tags = {p["callsign"].strip() for p in self._get_live_adsb_aircraft()}
        all_callsigns = sorted((set(CALLSIGN_PRESETS) | recorded_tags | adsb_tags) - {"AUTO-DETECT"})
        self.filter_cb["values"] = ["ALL"] + all_callsigns
        self.callsign_cb["values"] = ["AUTO-DETECT"] + all_callsigns
        self.assign_cb["values"] = all_callsigns

    def _on_scan_preset_selected(self, _event=None):
        selected = self.freqs_var.get()
        if selected in PRESET_TO_CALLSIGN:
            self.callsign_var.set(PRESET_TO_CALLSIGN[selected])

    def _on_callsign_selected(self, _event=None):
        cs = self.callsign_var.get()
        if cs in CALLSIGN_TO_PRESET:
            self.freqs_var.set(CALLSIGN_TO_PRESET[cs])

    def _resolve_tag(self, freq_mhz):
        chosen = self.callsign_var.get().strip()
        if chosen and chosen != "AUTO-DETECT":
            return chosen

        facility = FREQ_TO_FACILITY.get(round(freq_mhz, 3), f"FREQ-{freq_mhz:.3f}")

        # If recording VHF Airband (108-137 MHz), attach most recent low-altitude ADS-B flight callsign
        if 108.0 < freq_mhz <= 137.0:
            planes = self._get_live_adsb_aircraft()
            low_alt_planes = []
            for p in planes:
                alt_str = str(p.get("altitude", "")).replace("ft", "").replace(",", "").strip()
                try:
                    if int(alt_str) <= 6500:
                        low_alt_planes.append(p)
                except ValueError:
                    low_alt_planes.append(p)
            candidates = low_alt_planes if low_alt_planes else planes
            if candidates:
                flight = candidates[0]["callsign"].strip()
                return f"{facility}_{flight}"

        return facility

    def start_hunt(self):
        if self.running:
            return
        if self.on_before_start:
            self.on_before_start()
        self.running = True
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        self.after(250, lambda: threading.Thread(target=self._hunt_worker, daemon=True).start())

    def stop_hunt(self):
        self.running = False
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")

    def _infer_mode(self, f):
        if 87.5 <= f <= 108.0:
            return "WFM (Broadcast FM)"
        return "AM (Airband)" if 108.0 < f <= 137.0 else "NFM (Weather / Ham)"

    def _hunt_worker(self):
        try:
            freq_list = [float(x.strip()) for x in self.freqs_var.get().split(",") if x.strip()]
        except ValueError:
            self.runner.log("[RECORDER ERROR] Invalid comma-separated frequency list.")
            self.after(0, self.stop_hunt)
            return

        hw_offset = 250_000
        chunk = 100_000
        idx = 0

        while self.running and freq_list:
            freq_mhz = freq_list[idx % len(freq_list)]
            idx += 1
            mode = self._infer_mode(freq_mhz)
            demod = AudioDemodulator(mode, hw_offset_hz=hw_offset, chunk_samples=chunk)
            self.after(0, self.status_var.set, f"SCAN {freq_mhz:.3f} MHz | THRESH {self.squelch_var.get():.1f} dB")

            cmd = [
                "hackrf_transfer.exe", "-r", "-",
                "-f", str(int(freq_mhz * 1_000_000) - hw_offset),
                "-s", "2000000", "-a", SAFE_AMP,
                "-l", str(self.lna_var.get()), "-g", str(self.vga_var.get()),
            ]

            audio_chunks = []
            peak_db = -120.0
            silent_chunks = 0
            dwell_chunks = 0
            afc_hz = 0.0

            try:
                self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                while self.running:
                    raw = self.proc.stdout.read(chunk * 2)
                    if len(raw) < chunk * 2:
                        break
                    dwell_chunks += 1
                    thresh = self.squelch_var.get()
                    audio, sig_db, afc_hz = demod.process(
                        raw, afc_hz, thresh, True, 1.0, run_afc=(dwell_chunks == 1)
                    )
                    if sig_db >= thresh:
                        audio_chunks.append(audio)
                        peak_db = max(peak_db, sig_db)
                        silent_chunks = 0
                        self.after(0, self.status_var.set, f"● REC {freq_mhz:.3f} MHz | SIG {sig_db:.1f} dB")
                    else:
                        silent_chunks += 1
                        if not audio_chunks and dwell_chunks >= 8:
                            break
                        if audio_chunks and silent_chunks >= 24:
                            break
            finally:
                if self.proc and self.proc.poll() is None:
                    self.proc.terminate()

            if len(audio_chunks) >= 10:
                tag = self._resolve_tag(freq_mhz)
                entry = self.store.add_recording(
                    tag, freq_mhz, mode, peak_db, np.concatenate(audio_chunks)
                )
                self.runner.log(f"[CAPTURED] {entry['callsign']} @ {freq_mhz:.3f} MHz ({entry['duration']}, {peak_db:.1f} dB)")
                self.after(0, self._refresh_table)

    def _refresh_table(self):
        self._sync_adsb_dropdowns()
        selected = self.filter_var.get()
        for row in self.tree.get_children():
            self.tree.delete(row)

        row_num = 0
        for idx, r in enumerate(self.store.records):
            if selected != "ALL" and r["callsign"] != selected:
                continue
            tag = "even" if row_num % 2 == 0 else "odd"
            row_num += 1
            self.tree.insert("", "end", iid=str(idx), tags=(tag,), values=(
                r["timestamp"], r["callsign"], r["freq"], r["mode"],
                r["peak_db"], r["duration"], r["file"]
            ))

    def _assign_callsign(self):
        sel = self.tree.selection()
        new_cs = self.assign_var.get().strip()
        if not sel or not new_cs:
            return
        idx = int(sel[0])
        self.store.assign_callsign(idx, new_cs)
        self._refresh_table()
        self.runner.log(f"[TAGGED] Assigned callsign '{new_cs}' to {self.store.records[idx]['file']}")

    def _play_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        wav_path = self.store.records[int(sel[0])]["file"]
        if not os.path.exists(wav_path):
            self.runner.log(f"[ERROR] File not found: {wav_path}")
            return
        if self.wav_player:
            self.status_var.set(f"PLAYING {os.path.basename(wav_path)}")
            self.wav_player.play(wav_path)
