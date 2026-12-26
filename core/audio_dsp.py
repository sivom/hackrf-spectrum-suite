import numpy as np
from scipy.signal import firwin, lfilter


class AudioDemodulator:
    def __init__(self, mode, fs=2_000_000, hw_offset_hz=250_000, chunk_samples=100_000):
        self.mode = mode
        self.fs = fs
        self.dec1 = 10
        self.dec2 = 5
        self.fs_audio = 40_000

        t_2m = np.arange(chunk_samples, dtype=np.float32) / fs
        self.lo_hw = np.exp(-1j * 2 * np.pi * hw_offset_hz * t_2m).astype(np.complex64)

        s1_cutoff = 85_000 if mode.startswith("WFM") else 12_000
        self.taps_s1 = firwin(95, cutoff=s1_cutoff, fs=fs).astype(np.float32)
        self.zi_s1 = np.zeros(len(self.taps_s1) - 1, dtype=np.complex64)

        cutoff = 11_500 if mode.startswith("WFM") else 3_600
        self.taps_aud = firwin(65, cutoff=cutoff, fs=200_000).astype(np.float32)
        self.zi_aud = np.zeros(len(self.taps_aud) - 1, dtype=np.float32)

        dt = 1.0 / self.fs_audio
        alpha = dt / (75e-6 + dt)
        self.deemph_b = np.array([alpha], dtype=np.float32)
        self.deemph_a = np.array([1.0, -(1.0 - alpha)], dtype=np.float32)
        self.zi_deemph = np.zeros(1, dtype=np.float32)

        self.t_200k = np.arange(chunk_samples // self.dec1, dtype=np.float32) / 200_000.0
        self.prev_sample = np.complex64(0j)
        self.phase_acc = 0.0
        self.gate_gain = 0.0

    def find_micro_step_offset(self, z_200k):
        if self.mode.startswith("AM"):
            return 0.0
        n = len(z_200k)
        win = np.hanning(n).astype(np.float32)
        spec = np.abs(np.fft.fftshift(np.fft.fft(z_200k * win)))
        freqs = np.fft.fftshift(np.fft.fftfreq(n, d=1.0 / 200_000.0))

        span = 60_000 if self.mode.startswith("WFM") else 15_000
        mask = np.abs(freqs) <= span
        sub_freqs, sub_spec = freqs[mask], spec[mask]

        if self.mode.startswith("WFM"):
            sub_spec = np.convolve(sub_spec, np.ones(15, dtype=np.float32) / 15.0, mode="same")
        return float(sub_freqs[np.argmax(sub_spec)])

    def strip_static(self, audio):
        spec = np.fft.rfft(audio)
        mag, phase = np.abs(spec), np.angle(spec)
        floor = np.percentile(mag, 35)
        thresh = floor * (1.8 if self.mode.startswith("WFM") else 2.0)
        gain = np.clip((mag - floor * 0.8) / (thresh + 1e-9), 0.08, 1.0)
        return np.fft.irfft(mag * gain * np.exp(1j * phase), n=len(audio)).astype(np.float32)

    def _apply_smooth_squelch(self, audio, open_gate):
        target = 1.0 if open_gate else 0.0
        ramp = np.linspace(self.gate_gain, target, min(400, len(audio)), dtype=np.float32)
        env = np.full(len(audio), target, dtype=np.float32)
        env[:len(ramp)] = ramp
        self.gate_gain = target
        return audio * env

    def process(self, raw_bytes, afc_hz, squelch_db, strip_noise, volume, run_afc=False):
        iq_i8 = np.frombuffer(raw_bytes, dtype=np.int8)
        z = ((iq_i8[0::2].astype(np.float32) + 1j * iq_i8[1::2].astype(np.float32)) / 128.0) * self.lo_hw
        z_filt, self.zi_s1 = lfilter(self.taps_s1, 1.0, z, zi=self.zi_s1)
        z_200k = z_filt[::self.dec1]

        new_afc_hz = 0.0 if self.mode.startswith("AM") else afc_hz
        if run_afc and not self.mode.startswith("AM"):
            new_afc_hz = round(self.find_micro_step_offset(z_200k) / 1000.0) * 1000.0

        if new_afc_hz != 0.0:
            phases = self.phase_acc - 2.0 * np.pi * new_afc_hz * self.t_200k
            self.phase_acc = float((phases[-1] - 2.0 * np.pi * new_afc_hz / 200_000.0) % (2.0 * np.pi))
            z_200k = z_200k * np.exp(1j * phases).astype(np.complex64)

        sig_db = 10.0 * np.log10(float(np.mean(np.abs(z_200k) ** 2)) + 1e-12)
        carrier_present = sig_db >= squelch_db

        if self.mode.startswith("WFM"):
            diff = z_200k[1:] * np.conj(z_200k[:-1])
            first = z_200k[0] * np.conj(self.prev_sample)
            self.prev_sample = z_200k[-1]
            demod = np.angle(np.concatenate(([first], diff))) * 0.35
            aud_filt, self.zi_aud = lfilter(self.taps_aud, 1.0, demod, zi=self.zi_aud)
            audio, self.zi_deemph = lfilter(self.deemph_b, self.deemph_a, aud_filt[::self.dec2], zi=self.zi_deemph)
            gate_open = carrier_present
        elif self.mode.startswith("NFM"):
            diff = z_200k[1:] * np.conj(z_200k[:-1])
            first = z_200k[0] * np.conj(self.prev_sample)
            self.prev_sample = z_200k[-1]
            demod = np.angle(np.concatenate(([first], diff))) * 1.5
            hf_noise = float(np.std(np.diff(demod)))
            quiet_carrier = hf_noise < 0.85
            aud_filt, self.zi_aud = lfilter(self.taps_aud, 1.0, demod, zi=self.zi_aud)
            audio = aud_filt[::self.dec2]
            gate_open = carrier_present and quiet_carrier
        else:  # AM (Airband)
            env = np.abs(z_200k)
            carrier_level = float(np.mean(env)) + 1e-6
            am_depth = (env - carrier_level) / carrier_level
            aud_filt, self.zi_aud = lfilter(self.taps_aud, 1.0, am_depth * 0.85, zi=self.zi_aud)
            audio = aud_filt[::self.dec2]
            gate_open = carrier_present

        audio = audio - np.mean(audio)
        if strip_noise:
            audio = self.strip_static(audio)
        audio = self._apply_smooth_squelch(audio, gate_open)
        return (audio * volume).astype(np.float32), sig_db, new_afc_hz

