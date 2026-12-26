import subprocess
import sys
import os
import time
from datetime import datetime

# Enforces safe defaults for your board: Amp OFF (-a 0), balanced LNA/VGA
SAFE_GAIN = ["-a", "0", "-l", "32", "-g", "32"]

PRESETS = {
    "1": ("FM Broadcast (NYC/NJ)", "88:108", "250000"),
    "2": ("Civil Airband (Teterboro/EWR)", "118:137", "25000"),
    "3": ("NOAA Weather & Marine VHF", "156:163", "25000"),
    "4": ("ISM / Keyfobs / Weather Sensors", "310:440", "50000"),
    "5": ("UHF Public Safety / GMRS / FRS", "450:470", "25000"),
    "6": ("ISM / LoRa / Smart Meters (915 MHz)", "902:928", "100000"),
    "7": ("Aircraft ADS-B Transponders", "1088:1092", "500000"),
    "8": ("2.4 GHz Wi-Fi / Bluetooth / ISM", "2400:2485", "1000000"),
    "9": ("5.8 GHz Wi-Fi / FPV / Radar", "5725:5875", "1000000"),
}

def run_cmd(cmd):
    print(f"\n[EXEC] {' '.join(cmd)}\n" + "-" * 60)
    try:
        subprocess.run(cmd, check=False)
    except FileNotFoundError:
        print(f"[ERROR] Command not found: {cmd[0]}. Verify C:\\systools\\hackrf-tools-windows is in PATH.")
    except KeyboardInterrupt:
        print("\n[STOPPED] Interrupted by user.")

def board_diagnostics():
    print("\n=== 1. BOARD & CLOCK DIAGNOSTICS ===")
    run_cmd(["hackrf_info.exe"])
    run_cmd(["hackrf_clock.exe", "-a"])
    run_cmd(["hackrf_clock.exe", "-i"])
    run_cmd(["hackrf_operacake.exe", "-l"])

def usb_benchmark():
    print("\n=== 2. USB BUS THROUGHPUT BENCHMARK (20 MSPS) ===")
    run_cmd(["hackrf_transfer.exe", "-r", "NUL", "-s", "20000000", "-n", "20000000"])

def spectrum_scanner():
    print("\n=== 3. WIDEBAND SPECTRUM SCANNER (hackrf_sweep) ===")
    for k, (name, freq, _) in PRESETS.items():
        print(f"  {k}. {name} ({freq} MHz)")
    print("  C. Custom Frequency Range (e.g., 1:6000)")
    choice = input("\nSelect band preset [1-9 or C]: ").strip().upper()

    if choice in PRESETS:
        name, freq_range, bin_w = PRESETS[choice]
        print(f"\nScanning {name} ({freq_range} MHz)...")
    elif choice == "C":
        freq_range = input("Enter start:stop MHz (e.g. 100:500): ").strip()
        bin_w = input("Enter bin width in Hz (e.g. 250000): ").strip() or "250000"
    else:
        print("Invalid selection.")
        return

    mode = input("Single snapshot (1) or Continuous live sweep (C)? [1/C]: ").strip().upper()
    save_csv = input("Save sweep data to CSV file? [y/N]: ").strip().lower() == "y"

    cmd = ["hackrf_sweep.exe", "-f", freq_range, "-w", bin_w] + SAFE_GAIN
    if mode != "C":
        cmd.append("-1")
    if save_csv:
        fname = f"sweep_{freq_range.replace(':', '-')}_{datetime.now().strftime('%H%M%S')}.csv"
        cmd.extend(["-r", fname])
        print(f"Logging sweep to {fname}...")

    run_cmd(cmd)

def iq_recorder():
    print("\n=== 4. RAW IQ SIGNAL CAPTURE (hackrf_transfer) ===")
    freq_mhz = input("Center frequency in MHz (e.g. 104.3 or 433.92): ").strip()
    sec = float(input("Duration in seconds (e.g. 3): ").strip() or "3")
    sr_msps = float(input("Sample rate in MSPS [2 to 20, default 2]: ").strip() or "2")

    freq_hz = str(int(float(freq_mhz) * 1_000_000))
    sr_hz = int(sr_msps * 1_000_000)
    num_samples = str(int(sr_hz * sec))
    fname = f"iq_{freq_mhz}MHz_{int(sr_msps)}MSPS_{datetime.now().strftime('%H%M%S')}.iq"

    print(f"\nRecording {sec}s at {freq_mhz} MHz ({sr_msps} MSPS) -> {fname}")
    print(f"Estimated file size: {(int(num_samples) * 2) / (1024*1024):.1f} MB")
    cmd = [
        "hackrf_transfer.exe",
        "-r", fname,
        "-f", freq_hz,
        "-s", str(sr_hz),
        "-n", num_samples,
    ] + SAFE_GAIN
    run_cmd(cmd)

def iq_quick_analyzer():
    print("\n=== 5. IQ FILE POWER & PEAK ANALYZER ===")
    iq_files = [f for f in os.listdir(".") if f.endswith(".iq")]
    if not iq_files:
        print("No .iq files found in current directory. Record one using Option 4 first.")
        return
    for idx, f in enumerate(iq_files, 1):
        print(f"  {idx}. {f} ({os.path.getsize(f)/(1024*1024):.2f} MB)")
    sel = int(input("Select file number: ").strip()) - 1
    fname = iq_files[sel]

    try:
        import numpy as np
    except ImportError:
        print("[ERROR] NumPy not installed. Install via: pip install numpy")
        return

    raw = np.fromfile(fname, dtype=np.int8, count=2_000_000)
    iq = raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
    iq /= 128.0
    power_dbfs = 10 * np.log10(np.mean(np.abs(iq) ** 2) + 1e-12)
    peak_mag = np.max(np.abs(iq))
    print(f"\nFile: {fname}")
    print(f"  Samples analyzed : {len(iq):,}")
    print(f"  Average Power    : {power_dbfs:.2f} dBFS")
    print(f"  Peak Amplitude   : {peak_mag:.3f} (1.000 = ADC clipping)")

def hardware_controls():
    print("\n=== 6. HARDWARE & ANTENNA PORT CONTROLS ===")
    print("  1. Check Bias-Tee status / Turn Bias-Tee OFF (Recommended safe state)")
    print("  2. Turn Bias-Tee ON (3.3V DC on ANT port - ONLY for active LNAs!)")
    print("  3. Read MAX2837 transceiver register 0 (hackrf_debug)")
    sub = input("Select option [1-3]: ").strip()
    if sub == "1":
        run_cmd(["hackrf_biast.exe", "-b", "0"])
    elif sub == "2":
        confirm = input("WARNING: Do not enable if using a DC-shorted antenna. Continue? [y/N]: ").lower()
        if confirm == "y":
            run_cmd(["hackrf_biast.exe", "-b", "1"])
    elif sub == "3":
        run_cmd(["hackrf_debug.exe", "--max2837", "-n", "0", "-r"])

def main():
    while True:
        print("\n" + "=" * 60)
        print("  HACKRF ONE FULL-SPECTRUM & HARDWARE SUITE (SAFE MODE: -a 0)")
        print("=" * 60)
        print("  1. Board, Firmware & Clock Diagnostics")
        print("  2. USB 20 MSPS Bandwidth Stress Test")
        print("  3. Wideband Spectrum Scanner (1 MHz - 6 GHz Presets)")
        print("  4. Record Raw IQ Capture (.iq)")
        print("  5. Analyze IQ File Power & Clipping (NumPy)")
        print("  6. Bias-Tee & Transceiver Register Controls")
        print("  0. Exit")
        choice = input("\nSelect an option [0-6]: ").strip()

        if choice == "1":
            board_diagnostics()
        elif choice == "2":
            usb_benchmark()
        elif choice == "3":
            spectrum_scanner()
        elif choice == "4":
            iq_recorder()
        elif choice == "5":
            iq_quick_analyzer()
        elif choice == "6":
            hardware_controls()
        elif choice == "0":
            break

if __name__ == "__main__":
    main()
