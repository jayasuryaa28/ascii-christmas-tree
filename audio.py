"""Procedural ambient celesta / music-box synthesizer using only Python stdlib."""

import math
import os
import struct
import tempfile
import wave

try:
    import winsound
except ImportError:
    winsound = None


# Dreamy minor-9th / celestial chord progression (frequencies in Hz)
# Inspired by moody ambient trip-hop & winter music-box tones
CHORDS = [
    [220.00, 261.63, 329.63, 392.00, 493.88],  # Am9
    [174.61, 220.00, 261.63, 329.63, 392.00],  # Fmaj9
    [196.00, 246.94, 293.66, 349.23, 440.00],  # G6/9
    [164.81, 196.00, 246.94, 293.66, 392.00],  # Em7
]


def generate_ambient_wav(filepath: str, duration_per_chord: float = 2.4, sample_rate: int = 22050) -> str:
    """Synthesize a seamless looping ambient winter track into a WAV file."""
    total_duration = duration_per_chord * len(CHORDS)
    num_samples = int(total_duration * sample_rate)
    samples = [0.0] * num_samples

    # 1. Warm sub-pad + shimmer harmonics for each chord
    for idx, chord in enumerate(CHORDS):
        start_sample = int(idx * duration_per_chord * sample_rate)
        chord_samples = int(duration_per_chord * sample_rate)

        for n in range(chord_samples):
            t = n / sample_rate
            # Smooth bell-shaped crossfade envelope per chord
            progress = n / chord_samples
            env = math.sin(math.pi * progress) ** 0.65

            val = 0.0
            # Deep warm bass root (octave below)
            bass_freq = chord[0] * 0.5
            val += 0.28 * math.sin(2.0 * math.pi * bass_freq * t)

            # Soft pad tones
            for i, freq in enumerate(chord[:3]):
                detune = 1.0 + (0.002 if i % 2 == 0 else -0.002)
                val += 0.12 * math.sin(2.0 * math.pi * freq * detune * t)

            pos = (start_sample + n) % num_samples
            samples[pos] += val * env

        # 2. Sparkling celesta arpeggio notes within the chord
        arp_step = duration_per_chord / 6.0
        for step in range(6):
            note_freq = chord[step % len(chord)] * (2.0 if step >= 4 else 1.0)
            note_start = start_sample + int(step * arp_step * sample_rate)
            note_len = int(1.6 * sample_rate)
            for k in range(note_len):
                nt = k / sample_rate
                decay = math.exp(-3.4 * nt) * (1.0 - math.exp(-80.0 * nt))
                # Bell-like FM-ish harmonic
                bell = (
                    0.18 * math.sin(2.0 * math.pi * note_freq * nt)
                    + 0.06 * math.sin(2.0 * math.pi * (note_freq * 2.0) * nt) * math.exp(-5.0 * nt)
                )
                pos = (note_start + k) % num_samples
                samples[pos] += bell * decay

    # Normalize softly to prevent clipping
    peak = max((abs(s) for s in samples), default=1.0)
    scale = 0.72 / max(peak, 1e-6)

    with wave.open(filepath, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        pcm = bytearray()
        for s in samples:
            clamped = max(-1.0, min(1.0, s * scale))
            pcm.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(pcm))

    return filepath


class AmbientPlayer:
    """Manages background looping playback on Windows using stdlib winsound."""

    def __init__(self) -> None:
        self._wav_path: str | None = None
        self.playing = False
        self.supported = winsound is not None

    def start(self) -> bool:
        if not self.supported:
            return False
        if self._wav_path is None or not os.path.exists(self._wav_path):
            fd, path = tempfile.mkstemp(prefix="ascii_tree_", suffix=".wav")
            os.close(fd)
            self._wav_path = generate_ambient_wav(path)
        winsound.PlaySound(self._wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
        self.playing = True
        return True

    def stop(self) -> None:
        if self.supported and self.playing:
            winsound.PlaySound(None, winsound.SND_PURGE)
        self.playing = False

    def toggle(self) -> bool:
        if self.playing:
            self.stop()
        else:
            self.start()
        return self.playing

    def cleanup(self) -> None:
        self.stop()
        if self._wav_path and os.path.exists(self._wav_path):
            try:
                os.remove(self._wav_path)
            except OSError:
                pass
