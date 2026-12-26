import numpy as np
from scipy.signal import find_peaks

def parse_sweep_csv(filepath):
    """Parses hackrf_sweep CSV output into sorted (freqs_mhz, powers_db) arrays."""
    bins = {}
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 7:
                continue
            try:
                hz_low = float(parts[2])
                hz_bin = float(parts[4])
                db_vals = [float(x) for x in parts[6:] if x]
                for i, db in enumerate(db_vals):
                    freq_mhz = (hz_low + i * hz_bin) / 1e6
                    bins[freq_mhz] = max(bins.get(freq_mhz, -120.0), db)
            except ValueError:
                continue

    if not bins:
        return np.array([]), np.array([])

    freqs = np.array(sorted(bins.keys()))
    powers = np.array([bins[f] for f in freqs])
    return freqs, powers

def find_all_peaks(freqs, powers, prominence_db=6.0, max_peaks=150):
    """Finds all distinct local signal peaks above the noise floor, sorted strongest first."""
    if len(freqs) < 3:
        return []
    noise_floor = float(np.median(powers))
    peak_indices, _ = find_peaks(
        powers,
        height=noise_floor + prominence_db,
        prominence=prominence_db,
        distance=2
    )
    if len(peak_indices) == 0:
        idx = np.argsort(powers)[::-1][:20]
        return [(float(freqs[i]), float(powers[i])) for i in idx]

    sorted_idx = peak_indices[np.argsort(powers[peak_indices])[::-1]][:max_peaks]
    return [(float(freqs[i]), float(powers[i])) for i in sorted_idx]

def analyze_iq_file(filepath, max_samples=2_000_000):
    """Computes average power (dBFS) and peak amplitude for signed 8-bit IQ."""
    raw = np.fromfile(filepath, dtype=np.int8, count=max_samples * 2)
    if len(raw) < 2:
        return None
    iq = (raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)) / 128.0
    power_dbfs = 10.0 * np.log10(np.mean(np.abs(iq) ** 2) + 1e-12)
    peak_mag = float(np.max(np.abs(iq)))
    return {
        "samples": len(iq),
        "power_dbfs": power_dbfs,
        "peak_mag": peak_mag,
    }
