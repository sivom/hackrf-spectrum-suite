import time
import numpy as np

CHARSET = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ#####_###############0123456789######"

def _crc24_ok(bits):
    poly = 0xFFF409
    crc = 0
    for b in bits[:-24]:
        crc = ((crc << 1) | int(b)) ^ (poly if (crc & 0x800000) else 0)
        crc &= 0xFFFFFF
    rem = 0
    for b in bits[-24:]:
        rem = (rem << 1) | int(b)
    return crc == rem

def _bits_to_int(bits):
    val = 0
    for b in bits:
        val = (val << 1) | int(b)
    return val

class ADSBTracker:
    def __init__(self):
        self.aircraft = {}
        self.total_preambles = 0
        self.total_valid = 0

    def decode_iq_chunk(self, raw_bytes):
        """Vectorized Mode-S / ADS-B preamble detector with HackRF DC-offset removal."""
        iq = np.frombuffer(raw_bytes, dtype=np.int8).astype(np.float32)
        if len(iq) < 520:
            return list(self.aircraft.values())

        # Remove HackRF zero-IF DC spike before computing envelope magnitude
        i_ch = iq[0::2]
        q_ch = iq[1::2]
        mag = np.hypot(i_ch - np.mean(i_ch), q_ch - np.mean(q_ch))

        noise_floor = float(np.median(mag))
        thresh = max(noise_floor * 2.4, 3.8)
        n = len(mag) - 246

        p0, p2, p7, p9 = mag[0:n], mag[2:n+2], mag[7:n+7], mag[9:n+9]
        p_hi = np.minimum(np.minimum(p0, p2), np.minimum(p7, p9))
        p_lo = np.maximum(
            np.maximum(mag[1:n+1], mag[3:n+3]),
            np.maximum(np.maximum(mag[4:n+4], mag[5:n+5]), np.maximum(mag[6:n+6], mag[8:n+8]))
        )

        candidates = np.where((p_hi > thresh) & (p_lo < p_hi * 0.72))[0]
        self.total_preambles += len(candidates)
        now = time.time()
        last_idx = -240

        for idx in candidates:
            if idx - last_idx < 220:
                continue
            for phase in (0, 1):
                data_start = idx + 16 + phase
                if data_start + 224 > len(mag):
                    break
                s0 = mag[data_start:data_start + 224:2]
                s1 = mag[data_start + 1:data_start + 224:2]
                bits = (s0 > s1).astype(np.uint8)
                df = _bits_to_int(bits[0:5])
                if df in (17, 18) and _crc24_ok(bits):
                    self.total_valid += 1
                    self._parse_df17(bits, now)
                    last_idx = idx
                    break

        stale = [k for k, v in self.aircraft.items() if now - v["last_seen"] > 300]
        for k in stale:
            del self.aircraft[k]
        return list(self.aircraft.values())

    def _parse_df17(self, bits, now):
        icao = f"{_bits_to_int(bits[8:32]):06X}"
        tc = _bits_to_int(bits[32:37])
        entry = self.aircraft.setdefault(icao, {
            "icao": icao, "callsign": "---", "altitude": "---",
            "speed": "---", "heading": "---", "vert_rate": "---",
            "msgs": 0, "last_seen": now
        })
        entry["msgs"] += 1
        entry["last_seen"] = now

        if 1 <= tc <= 4:
            chars = []
            for i in range(8):
                c_idx = _bits_to_int(bits[40 + i * 6:46 + i * 6])
                chars.append(CHARSET[c_idx] if c_idx < len(CHARSET) else " ")
            cs = "".join(chars).strip("_ ")
            if cs:
                entry["callsign"] = cs

        elif 9 <= tc <= 18:
            alt_bits = np.concatenate((bits[40:47], bits[48:52]))
            if bits[47] == 1:
                alt_ft = _bits_to_int(alt_bits) * 25 - 1000
                entry["altitude"] = f"{alt_ft:,} ft"

        elif tc == 19:
            sub = _bits_to_int(bits[37:40])
            if sub in (1, 2):
                ew_dir = int(bits[45])
                ew_vel = _bits_to_int(bits[46:56]) - 1
                ns_dir = int(bits[56])
                ns_vel = _bits_to_int(bits[57:67]) - 1
                if ew_vel >= 0 and ns_vel >= 0:
                    vx = -ew_vel if ew_dir else ew_vel
                    vy = -ns_vel if ns_dir else ns_vel
                    spd = int(np.hypot(vx, vy) * (4 if sub == 2 else 1))
                    hdg = int((np.degrees(np.arctan2(vx, vy)) + 360) % 360)
                    entry["speed"] = f"{spd} kt"
                    entry["heading"] = f"{hdg:03d}°"
                vr_sign = int(bits[68])
                vr_val = (_bits_to_int(bits[69:78]) - 1) * 64
                if vr_val >= 0:
                    entry["vert_rate"] = f"{'-' if vr_sign else '+'}{vr_val} fpm"
