import json
import os
import wave
from datetime import datetime
import numpy as np


class CaptureStore:
    def __init__(self, capture_dir="captures"):
        self.capture_dir = capture_dir
        self.log_path = os.path.join(capture_dir, "callsign_log.json")
        os.makedirs(self.capture_dir, exist_ok=True)
        self.records = self.load()

    def load(self):
        if os.path.exists(self.log_path):
            try:
                with open(self.log_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    def save(self):
        with open(self.log_path, "w", encoding="utf-8") as f:
            json.dump(self.records, f, indent=2)

    def add_recording(self, callsign, freq_mhz, mode, peak_db, audio_f32):
        tag = callsign.strip() or "UNASSIGNED"
        folder = os.path.join(self.capture_dir, tag)
        os.makedirs(folder, exist_ok=True)

        ts_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        wav_path = os.path.join(folder, f"{tag}_{freq_mhz:.3f}MHz_{ts_str}.wav")

        pcm16 = np.clip(audio_f32 * 32767.0, -32768, 32767).astype(np.int16)
        with wave.open(wav_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(40000)
            wf.writeframes(pcm16.tobytes())

        dur_sec = len(pcm16) / 40000.0
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "callsign": tag,
            "freq": f"{freq_mhz:.3f}",
            "mode": mode.split(" ")[0],
            "peak_db": f"{peak_db:.1f}",
            "duration": f"{dur_sec:.1f}s",
            "file": wav_path,
        }
        self.records.insert(0, entry)
        self.save()
        return entry

    def assign_callsign(self, index, new_callsign):
        self.records[index]["callsign"] = new_callsign.strip()
        self.save()
