import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk
from core.config import SAFE_AMP
from core.adsb import ADSBTracker
from ui.theme import (
    color_btn, style_treeview_rows, TROUGH_DARK,
    ACCENT_CYAN, ACCENT_GREEN, ACCENT_RED, ACCENT_BLUE, ACCENT_PURPLE
)

class AirbandTab(ttk.Frame):
    def __init__(self, parent, runner, on_play_voice=None, shared=None):
        super().__init__(parent, padding=10)
        self.runner = runner
        self.on_play_voice = on_play_voice
        self.shared = shared or {}
        self.lna_var = self.shared.get("lna", tk.IntVar(value=40))
        self.vga_var = self.shared.get("vga", tk.IntVar(value=50))
        self.proc = None
        self.running = False
        self.tracker = ADSBTracker()
        self.shared["adsb_tracker"] = self.tracker
        self._build_ui()

    def _build_ui(self):
        atc_grp = ttk.LabelFrame(self, text="LOCAL AIRPORT ATC VOICE FREQUENCIES (AM MODE — CLICK TO LISTEN)", padding=8)
        atc_grp.pack(fill="x", pady=4)
        for col in range(4):
            atc_grp.columnconfigure(col, weight=1)

        atc_channels = [
            ("Teterboro (TEB) ATIS", "132.85", ACCENT_BLUE),
            ("Teterboro (TEB) Tower", "119.50", ACCENT_BLUE),
            ("Teterboro (TEB) Ground", "121.90", ACCENT_BLUE),
            ("Newark (EWR) ATIS", "115.70", ACCENT_CYAN),
            ("Newark (EWR) Tower", "118.30", ACCENT_CYAN),
            ("Newark (EWR) Approach", "127.60", ACCENT_CYAN),
            ("LaGuardia (LGA) Tower", "118.70", ACCENT_PURPLE),
            ("NY TRACON Approach", "120.80", ACCENT_PURPLE),
        ]
        for idx, (label, freq, bg) in enumerate(atc_channels):
            color_btn(atc_grp, f"✈ {label} ({freq} MHz)", lambda f=freq: self._tune_atc(f), bg=bg).grid(
                row=idx // 4, column=idx % 4, padx=4, pady=3, sticky="ew"
            )

        adsb_grp = ttk.LabelFrame(self, text="LIVE 1090 MHz ADS-B AIRCRAFT RADAR (SYNCS CALLSIGNS TO AUTO-RECORDER)", padding=8)
        adsb_grp.pack(fill="both", expand=True, pady=6)

        bar = ttk.Frame(adsb_grp)
        bar.pack(fill="x", pady=4)

        self.btn_start = color_btn(bar, "▶ Start 1090 MHz ADS-B Radar", self.start_adsb, bg=ACCENT_GREEN)
        self.btn_start.pack(side="left", padx=6)

        self.btn_stop = color_btn(bar, "■ Stop Radar", self.stop_adsb, bg=ACCENT_RED, state="disabled")
        self.btn_stop.pack(side="left", padx=4)

        self.count_var = tk.StringVar(value="Aircraft: 0 | Preambles: 0 | Valid Frames: 0")
        tk.Label(
            bar, textvariable=self.count_var, bg=TROUGH_DARK, fg=ACCENT_CYAN,
            font=("Consolas", 9, "bold"), padx=8, pady=3
        ).pack(side="right", padx=6)

        cols = ("icao", "callsign", "altitude", "speed", "heading", "vert_rate", "msgs", "age")
        self.tree = ttk.Treeview(adsb_grp, columns=cols, show="headings", height=11)
        style_treeview_rows(self.tree)
        headers = {
            "icao": ("ICAO Hex", 90),
            "callsign": ("Flight / Callsign", 130),
            "altitude": ("Altitude", 110),
            "speed": ("Ground Speed", 105),
            "heading": ("Heading", 85),
            "vert_rate": ("Vertical Rate", 115),
            "msgs": ("Frames", 70),
            "age": ("Last Seen", 85),
        }
        for col, (title, width) in headers.items():
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="center")
        self.tree.pack(fill="both", expand=True, pady=4)

    def _tune_atc(self, freq_mhz):
        self.stop_adsb()
        if self.on_play_voice:
            self.on_play_voice(freq_mhz, "AM (Airband)")

    def start_adsb(self):
        if self.running:
            return
        self.running = True
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        threading.Thread(target=self._adsb_worker, daemon=True).start()

    def stop_adsb(self):
        self.running = False
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")

    def _adsb_worker(self):
        cmd = [
            "hackrf_transfer.exe", "-r", "-",
            "-f", "1090000000", "-s", "2000000",
            "-a", SAFE_AMP,
            "-l", str(self.lna_var.get()),
            "-g", str(self.vga_var.get()),
        ]
        self.runner.log("\n[ADS-B] Listening for 1090 MHz Mode-S aircraft transponders...")
        chunk_bytes = 400_000

        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            while self.running:
                raw = self.proc.stdout.read(chunk_bytes)
                if len(raw) < chunk_bytes:
                    break
                planes = self.tracker.decode_iq_chunk(raw)
                self.after(0, self._refresh_table, planes)
        except Exception as e:
            self.runner.log(f"[ADS-B ERROR] {e}")
        finally:
            self.running = False
            self.after(0, lambda: self.btn_start.config(state="normal"))
            self.after(0, lambda: self.btn_stop.config(state="disabled"))

    def _refresh_table(self, planes):
        now = time.time()
        for row in self.tree.get_children():
            self.tree.delete(row)
        planes_sorted = sorted(planes, key=lambda p: p["last_seen"], reverse=True)
        for idx, p in enumerate(planes_sorted):
            age_s = int(now - p["last_seen"])
            tag = "even" if idx % 2 == 0 else "odd"
            self.tree.insert("", "end", tags=(tag,), values=(
                p["icao"], p["callsign"], p["altitude"], p["speed"],
                p["heading"], p["vert_rate"], p["msgs"], f"{age_s}s ago"
            ))
        self.count_var.set(
            f"Aircraft: {len(planes_sorted)} | Preambles: {self.tracker.total_preambles} | Valid Frames: {self.tracker.total_valid}"
        )
