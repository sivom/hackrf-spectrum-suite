from datetime import datetime
import json
import os
import subprocess
import threading
import tkinter as tk
from tkinter import ttk
import sounddevice as sd
from core.config import SAFE_AMP
from core.audio_dsp import AudioDemodulator
from core.dsp import parse_sweep_csv, find_all_peaks
from ui.theme import (
    color_btn, style_treeview_rows, BG_INPUT, FG_TEXT, TROUGH_DARK,
    ACCENT_CYAN, ACCENT_GREEN, ACCENT_AMBER, ACCENT_RED, ACCENT_BLUE, ACCENT_PURPLE
)

STATIONS_FILE = "saved_stations.json"

# Local NYC / North Jersey Station Metadata Directory
KNOWN_STATIONS = {
    88.3: ("WBGO", "Newark Public Radio (Jazz)"),
    89.5: ("WSOU", "Seton Hall Pirate Radio (Rock)"),
    89.9: ("WKCR", "Columbia University Radio"),
    90.7: ("WFUV", "Fordham Public Radio"),
    91.5: ("WNYE", "NYC Media Public Radio"),
    92.3: ("WINS-FM", "1010 WINS All News"),
    93.1: ("WPAT-FM", "93.1 Amor (Spanish)"),
    93.9: ("WNYC-FM", "NY Public Radio / NPR"),
    94.7: ("WXBK", "94.7 The Block (Classic Hip-Hop)"),
    95.5: ("WPLJ", "K-LOVE Contemporary"),
    96.3: ("WXNY", "La X 96.3"),
    97.1: ("WQHT", "Hot 97 (Hip-Hop / R&B)"),
    97.9: ("WSKQ", "Mega 97.9"),
    98.7: ("WEPN-FM", "ESPN New York Sports"),
    99.5: ("WBAI", "Pacifica Radio NYC"),
    100.3: ("WHTZ", "Z100 Top 40 Hit Music"),
    101.1: ("WCBS-FM", "Classic Hits 101.1"),
    101.9: ("WFAN-FM", "WFAN Sports Radio"),
    102.7: ("WNEW-FM", "NEW 102.7 Hot AC"),
    103.5: ("WKTU", "103.5 KTU Rhythmic AC"),
    104.3: ("WAXQ", "Q104.3 Classic Rock"),
    105.1: ("WWPR-FM", "Power 105.1"),
    105.9: ("WQXR-FM", "Classical Music NYC"),
    106.7: ("WLTW", "106.7 Lite FM"),
    107.5: ("WBLS", "107.5 WBLS R&B"),
    118.3: ("KEWR-TWR", "Newark Liberty Tower"),
    118.7: ("KLGA-TWR", "LaGuardia Tower"),
    119.1: ("KJFK-TWR", "JFK Tower"),
    119.5: ("KTEB-TWR", "Teterboro Tower"),
    121.9: ("KTEB-GND", "Teterboro Ground"),
    125.7: ("KTEB-TWR2", "Teterboro Tower Secondary"),
    127.6: ("N90-APP", "NY TRACON Approach"),
    132.85: ("KTEB-ATIS", "Teterboro Airport ATIS"),
    162.4: ("KEC56", "NOAA Weather (Northern NJ)"),
    162.475: ("KHB31", "NOAA Weather (Sussex / NJ)"),
    162.55: ("KWO35", "NOAA Weather (NYC / Metro)"),
}

SCAN_BANDS = {
    "FM Broadcast (88-108 MHz)": (88.0, 108.0, 50000),
    "NYC/NJ Airband (118-137 MHz)": (118.0, 137.0, 25000),
    "NOAA Weather (162.4-162.55 MHz)": (162.35, 162.60, 12500),
}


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
        self.last_sig_db = -90.0
        self.auto_tune_requested = False
        self.stations = self._load_stations()
        self.current_station_idx = -1

        self._build_ui()
        self._refresh_station_table()
    def _build_ui(self):
        ctrl = ttk.LabelFrame(self, text="LIVE AUDIO DEMODULATOR, AUTO-SCANNER & STATION STEPPER", padding=8)
        ctrl.pack(fill="x", pady=4)

        ttk.Label(ctrl, text="Frequency (MHz):", foreground=ACCENT_CYAN, font=("Segoe UI", 9, "bold")).grid(row=0, column=0, padx=4, sticky="w")
        self.freq_var = tk.StringVar(value="104.3")
        freq_entry = tk.Entry(
            ctrl, textvariable=self.freq_var, width=10, bg=TROUGH_DARK, fg=ACCENT_GREEN,
            insertbackground=ACCENT_GREEN, font=("Consolas", 12, "bold"), relief="flat", justify="center"
        )
        freq_entry.grid(row=0, column=1, padx=4, pady=3)
        freq_entry.bind("<Return>", lambda _e: self.tune_and_play(self.freq_var.get()))

        nav_frame = ttk.Frame(ctrl)
        nav_frame.grid(row=0, column=2, columnspan=2, padx=4)
        color_btn(nav_frame, "⏮ Prev", lambda: self._step_station(-1), bg=ACCENT_BLUE, width=7).pack(side="left", padx=2)
        color_btn(nav_frame, "⏭ Next", lambda: self._step_station(+1), bg=ACCENT_BLUE, width=7).pack(side="left", padx=2)
        for step, label in [(-0.2, "-0.2"), (-0.01, "-10k"), (+0.01, "+10k"), (+0.2, "+0.2")]:
            color_btn(nav_frame, label, lambda s=step: self._nudge_freq(s), bg=BG_INPUT, fg=FG_TEXT, width=5).pack(side="left", padx=2)

        ttk.Label(ctrl, text="Mode:", foreground=ACCENT_AMBER, font=("Segoe UI", 9, "bold")).grid(row=0, column=4, padx=4, sticky="e")
        self.mode_var = tk.StringVar(value="WFM (Broadcast FM)")
        mode_cb = ttk.Combobox(
            ctrl, textvariable=self.mode_var,
            values=["WFM (Broadcast FM)", "NFM (Weather / Ham)", "AM (Airband)"],
            width=19, state="readonly", font=("Segoe UI", 9, "bold")
        )
        mode_cb.grid(row=0, column=5, padx=4)
        mode_cb.bind("<<ComboboxSelected>>", lambda _e: self.tune_and_play(self.freq_var.get()) if self.running else None)

        self.noise_strip_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(ctrl, text="Strip Static Hiss", variable=self.noise_strip_var).grid(row=1, column=0, columnspan=2, padx=4, pady=5, sticky="w")

        act_frame = ttk.Frame(ctrl)
        act_frame.grid(row=1, column=2, columnspan=2, padx=4)
        color_btn(act_frame, "🎯 AFC Lock", self._trigger_auto_tune, bg=ACCENT_PURPLE).pack(side="left", padx=2)
        color_btn(act_frame, "💾 Save Current", self._save_current_station, bg=ACCENT_CYAN).pack(side="left", padx=2)

        self.btn_start = color_btn(ctrl, "▶ Listen Live", self.start_audio, bg=ACCENT_GREEN)
        self.btn_start.grid(row=1, column=4, padx=4, sticky="ew")

        self.btn_stop = color_btn(ctrl, "■ Stop Audio", self.stop_audio, bg=ACCENT_RED, state="disabled")
        self.btn_stop.grid(row=1, column=5, padx=4, sticky="ew")

        # Auto-Scan & Saved Presets Table
        list_frame = ttk.LabelFrame(self, text="AUTO-SCAN & SAVED STATION MEMORY LIST (DOUBLE-CLICK ANY ROW TO TUNE)", padding=8)
        list_frame.pack(fill="both", expand=True, pady=4)

        scan_bar = ttk.Frame(list_frame)
        scan_bar.pack(fill="x", pady=(0, 6))

        ttk.Label(scan_bar, text="Auto-Scan Band:", foreground=ACCENT_CYAN, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(2, 4))
        self.scan_band_var = tk.StringVar(value=list(SCAN_BANDS.keys())[0])
        ttk.Combobox(
            scan_bar, textvariable=self.scan_band_var, values=list(SCAN_BANDS.keys()),
            width=28, state="readonly", font=("Segoe UI", 9, "bold")
        ).pack(side="left", padx=4)

        self.btn_autoscan = color_btn(scan_bar, "🔍 Auto-Scan & Save Stations", self._run_autoscan, bg=ACCENT_AMBER)
        self.btn_autoscan.pack(side="left", padx=4)

        color_btn(scan_bar, "▶ Tune Selected", self._tune_selected_row, bg=ACCENT_GREEN).pack(side="right", padx=3)
        color_btn(scan_bar, "🗑 Delete Selected", self._delete_selected_row, bg=ACCENT_RED).pack(side="right", padx=3)

        cols = ("freq", "callsign", "name", "mode", "signal", "afc", "gains", "scanned_at")
        self.tree = ttk.Treeview(list_frame, columns=cols, show="headings", height=9)
        style_treeview_rows(self.tree)

        headers = {
            "freq": ("Freq (MHz)", 85),
            "callsign": ("Callsign / ID", 95),
            "name": ("Station / Facility Metadata", 220),
            "mode": ("Mode", 130),
            "signal": ("Peak (dB)", 80),
            "afc": ("AFC Offset", 80),
            "gains": ("LNA / VGA", 85),
            "scanned_at": ("Captured At", 135),
        }
        for col, (title, width) in headers.items():
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="center" if col != "name" else "w")

        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda _e: self._tune_selected_row())

    def _load_stations(self):
        if os.path.exists(STATIONS_FILE):
            try:
                with open(STATIONS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        # Seed default NYC / North Jersey presets on first run
        defaults = [
            (104.3, "WFM (Broadcast FM)", -42.0),
            (100.3, "WFM (Broadcast FM)", -44.0),
            (93.9, "WFM (Broadcast FM)", -45.0),
            (106.7, "WFM (Broadcast FM)", -43.0),
            (162.55, "NFM (Weather / Ham)", -38.0),
            (132.85, "AM (Airband)", -48.0),
        ]
        seeded = [self._build_metadata(f, m, p, 0.0) for f, m, p in defaults]
        self._persist_stations(seeded)
        return seeded

    def _persist_stations(self, data=None):
        target = self.stations if data is None else data
        with open(STATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(target, f, indent=2)

    def _lookup_station_info(self, freq_mhz):
        rounded = round(float(freq_mhz), 3)
        if rounded in KNOWN_STATIONS:
            return KNOWN_STATIONS[rounded]
        rounded_1 = round(float(freq_mhz), 1)
        if rounded_1 in KNOWN_STATIONS:
            return KNOWN_STATIONS[rounded_1]
        if 87.5 <= rounded <= 108.0:
            return (f"FM-{rounded:.1f}", "Broadcast FM Station")
        if 108.0 < rounded <= 137.0:
            return (f"AIR-{rounded:.3f}", "VHF Aviation / ATC")
        return (f"CH-{rounded:.3f}", "VHF Narrowband Signal")

    def _build_metadata(self, freq_mhz, mode, peak_db, afc_hz):
        callsign, name = self._lookup_station_info(freq_mhz)
        return {
            "freq": round(float(freq_mhz), 4),
            "callsign": callsign,
            "name": name,
            "mode": mode,
            "signal": f"{peak_db:.1f} dB",
            "afc": f"{afc_hz / 1000:+.1f} kHz",
            "gains": f"{self.lna_var.get()}/{self.vga_var.get()} dB",
            "scanned_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

    def _upsert_station(self, entry):
        for idx, existing in enumerate(self.stations):
            if abs(existing["freq"] - entry["freq"]) < 0.015:
                self.stations[idx] = entry
                return
        self.stations.append(entry)
        self.stations.sort(key=lambda x: x["freq"])

    def _refresh_station_table(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        for idx, st in enumerate(self.stations):
            tag = "even" if idx % 2 == 0 else "odd"
            self.tree.insert("", "end", iid=str(idx), tags=(tag,), values=(
                f"{st['freq']:.4f}".rstrip("0").rstrip("."),
                st["callsign"],
                st["name"],
                st["mode"],
                st["signal"],
                st["afc"],
                st["gains"],
                st["scanned_at"],
            ))

    def _step_station(self, direction):
        if not self.stations:
            return
        self.current_station_idx = (self.current_station_idx + direction) % len(self.stations)
        st = self.stations[self.current_station_idx]
        self.tree.selection_set(str(self.current_station_idx))
        self.tree.see(str(self.current_station_idx))
        self.tune_and_play(st["freq"], st["mode"])

    def _tune_selected_row(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        self.current_station_idx = idx
        st = self.stations[idx]
        self.tune_and_play(st["freq"], st["mode"])

    def _delete_selected_row(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        removed = self.stations.pop(idx)
        self._persist_stations()
        self._refresh_station_table()
        self.runner.log(f"[PRESETS] Removed {removed['freq']} MHz ({removed['callsign']})")

    def _save_current_station(self):
        try:
            freq_mhz = float(self.freq_var.get())
        except ValueError:
            return
        entry = self._build_metadata(freq_mhz, self.mode_var.get(), self.last_sig_db, self.afc_offset_hz)
        self._upsert_station(entry)
        self._persist_stations()
        self._refresh_station_table()
        self.runner.log(f"[SAVED] {entry['callsign']} ({entry['freq']} MHz) saved with metadata to {STATIONS_FILE}")

    def _snap_channel(self, freq_mhz):
        if 87.5 <= freq_mhz <= 108.0:
            return round((round((freq_mhz - 88.1) / 0.2) * 0.2) + 88.1, 1)
        return round(freq_mhz, 3)

    def _run_autoscan(self):
        was_running = self.running
        if was_running:
            self.stop_audio()
        self.btn_autoscan.config(state="disabled", text="⏳ Scanning...")
        self.after(300 if was_running else 0, self._execute_autoscan)

    def _execute_autoscan(self):
        band_name = self.scan_band_var.get()
        start_mhz, stop_mhz, bin_hz = SCAN_BANDS[band_name]
        csv_path = "autoscan_sweep.csv"
        if os.path.exists(csv_path):
            os.remove(csv_path)

        self.runner.log(f"\n[AUTO-SCAN] Sweeping {band_name} (Squelch >= {self.squelch_var.get():.1f} dB)...")
        cmd = [
            "hackrf_sweep.exe",
            "-f", f"{int(start_mhz)}:{int(stop_mhz + 1)}",
            "-w", str(bin_hz),
            "-a", SAFE_AMP,
            "-l", str(self.lna_var.get()),
            "-g", str(self.vga_var.get()),
            "-1",
            "-r", csv_path,
        ]
        self.runner.run_async(cmd, on_complete=lambda: self.after(0, lambda: self._finish_autoscan(csv_path, start_mhz, stop_mhz)))

    def _finish_autoscan(self, csv_path, start_mhz, stop_mhz):
        self.btn_autoscan.config(state="normal", text="🔍 Auto-Scan & Save Stations")
        if not os.path.exists(csv_path):
            self.runner.log("[AUTO-SCAN] No sweep data returned.")
            return

        freqs, powers = parse_sweep_csv(csv_path)
        if len(freqs) == 0:
            return

        thresh = self.squelch_var.get()
        peaks = find_all_peaks(freqs, powers, prominence_db=5.0, max_peaks=120)
        added = 0
        seen = set()

        for f_mhz, p_db in peaks:
            if p_db < thresh or not (start_mhz <= f_mhz <= stop_mhz):
                continue
            snapped = self._snap_channel(f_mhz)
            if snapped in seen:
                continue
            seen.add(snapped)
            mode = self._infer_mode(snapped)
            entry = self._build_metadata(snapped, mode, p_db, 0.0)
            self._upsert_station(entry)
            added += 1

        self._persist_stations()
        self._refresh_station_table()
        self.runner.log(f"[AUTO-SCAN COMPLETE] Saved {added} active stations with metadata to {STATIONS_FILE}.")

        if self.stations:
            self.current_station_idx = 0
            self.tree.selection_set("0")
            self.tune_and_play(self.stations[0]["freq"], self.stations[0]["mode"])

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
        callsign, station_name = self._lookup_station_info(base_mhz)
        self.runner.log(f"\n[AUDIO] Streaming {base_mhz} MHz — {callsign} ({station_name})...")

        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            with sd.OutputStream(samplerate=demod.fs_audio, channels=1, dtype="float32", latency="high") as stream:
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
                    self.last_sig_db = sig_db
                    if run_afc and new_afc != 0.0:
                        self.afc_offset_hz = new_afc
                        self.runner.log(f"[AFC LOCK] Shifted {new_afc/1000:+.1f} kHz -> {base_mhz + new_afc/1e6:.4f} MHz")
                    locked_f = base_mhz + self.afc_offset_hz / 1e6
                    self.after(0, self.status_var.set, f"RX {locked_f:.4f} MHz ({callsign}) | SIG: {sig_db:.1f} dB")
                    stream.write(audio)
        except Exception as e:
            self.runner.log(f"[AUDIO ERROR] {e}")
        finally:
            self.running = False
            self.after(0, lambda: self.btn_start.config(state="normal"))
            self.after(0, lambda: self.btn_stop.config(state="disabled"))
