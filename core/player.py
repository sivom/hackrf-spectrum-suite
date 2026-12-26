import threading
import wave
import numpy as np
import sounddevice as sd


class WavPlayer:
    def __init__(self, get_volume_fn, log_fn):
        self.get_volume = get_volume_fn
        self.log = log_fn
        self.playing = False
        self.paused = False
        self.stop_flag = False

    def play(self, filepath):
        self.stop()
        self.stop_flag = False
        self.paused = False
        self.playing = True
        threading.Thread(target=self._worker, args=(filepath,), daemon=True).start()

    def pause_toggle(self):
        if self.playing:
            self.paused = not self.paused
            self.log("[PLAYER] Paused." if self.paused else "[PLAYER] Resumed.")

    def stop(self):
        self.stop_flag = True
        self.playing = False
        self.paused = False
        sd.stop()

    def _worker(self, filepath):
        try:
            with wave.open(filepath, "rb") as wf:
                fs = wf.getframerate()
                block = 2000  # 50 ms chunks for instant volume & pause response
                with sd.OutputStream(samplerate=fs, channels=1, dtype="float32") as stream:
                    while not self.stop_flag:
                        if self.paused:
                            stream.write(np.zeros(block, dtype=np.float32))
                            continue
                        raw = wf.readframes(block)
                        if not raw:
                            break
                        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                        stream.write((samples * self.get_volume()).astype(np.float32))
        except Exception as e:
            self.log(f"[PLAYER ERROR] {e}")
        finally:
            self.playing = False
            self.paused = False
