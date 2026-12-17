"""Synthesise a line, read it backwards, reverse it and age it like old tape."""

import os
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pyloudnorm as pyln
import soundfile as sf
from scipy import signal

from .phones import flip_phones, phrases, script

OUTPUT_RATE = 44100
MODES = ("phonetic_reversal", "forward", "backwards")
DEFAULT_VOICE = "en_US-lessac-medium"


def default_voice_dir():
    return Path(os.environ.get("BACKSPOKEN_VOICES") or Path.home() / ".cache/backspoken/voices")


@dataclass(frozen=True)
class Layer:
    """A second performer mixed under the main voice."""

    voice: str
    pitch: float = 0.0
    gain: float = 1.0
    delay: float = 0.0


@dataclass(frozen=True)
class Line:
    """One line of dialogue and the treatment applied to it.

    mode: ``phonetic_reversal`` reads the line backwards and reverses the take,
    ``forward`` keeps natural speech, ``backwards`` plays natural speech in reverse.
    phrase is the longest run of words read backwards in one breath.
    pitch is in semitones, wet is the reverb share (0-1), band is the
    high-pass and low-pass corner in Hz. hiss is the tape noise level and
    wear (0-1) the amount of tape flutter and saturation; both are off by default.
    """

    id: str
    text: str
    mode: str = "phonetic_reversal"
    pitch: float = -2.0
    wet: float = 0.12
    band: tuple = (150.0, 7000.0)
    voice: str = DEFAULT_VOICE
    layers: tuple = ()
    hiss: float = 0.0
    wear: float = 0.0
    phrase: int = 6

    def __post_init__(self):
        low, high = self.band
        if self.mode not in MODES:
            raise ValueError(f"{self.id}: mode must be one of {', '.join(MODES)}")
        if not self.text.strip():
            raise ValueError(f"{self.id}: text is empty")
        if not 0 <= self.wet <= 1:
            raise ValueError(f"{self.id}: wet must be between 0 and 1")
        if self.phrase < 1:
            raise ValueError(f"{self.id}: phrase must be at least one word")
        if not 0 <= self.wear <= 1 or self.hiss < 0:
            raise ValueError(f"{self.id}: wear must be between 0 and 1 and hiss not negative")
        if not 0 <= low < high:
            raise ValueError(f"{self.id}: band must be [low, high] with low < high")

    @classmethod
    def from_dict(cls, data):
        known = set(cls.__dataclass_fields__)
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"Unknown line fields: {', '.join(sorted(unknown))}")
        values = dict(data)
        if "band" in values:
            values["band"] = tuple(values["band"])
        values["layers"] = tuple(Layer(**layer) for layer in values.get("layers", ()))
        return cls(**values)


def level(x):
    """Bring a phrase to a common loudness so takes sit evenly side by side."""
    return x * 0.1 / max(1e-7, np.sqrt(np.mean(x**2)))


def soften(x, rate, ratio=2.5):
    """Tame clicks: stop bursts that a reversed reading leaves stranded in silence.

    A sample may rise ``ratio`` times above the average level of the 40 ms
    around it; anything sharper is pulled back to that limit.
    """
    fast = round(0.002 * rate)
    slow = round(0.04 * rate)
    power = x**2
    peak = np.sqrt(signal.fftconvolve(power, np.ones(fast) / fast, mode="same").clip(0))
    body = np.sqrt(signal.fftconvolve(power, np.ones(slow) / slow, mode="same").clip(0))
    gain = np.minimum(1, ratio * (body + 1e-4) / (peak + 1e-4))
    return x * signal.fftconvolve(gain, np.ones(fast) / fast, mode="same")


def norm(x):
    return x / max(1e-7, np.max(np.abs(x)))


def bandpass(x, low, high, rate):
    if low:
        x = signal.sosfilt(signal.butter(4, low, btype="highpass", fs=rate, output="sos"), x)
    if high < rate / 2:
        x = signal.sosfilt(signal.butter(2, high, btype="lowpass", fs=rate, output="sos"), x)
    return x


@dataclass
class Studio:
    """Renders lines with Piper voices kept in ``voices``.

    Every line is rendered from its own seed, so a line sounds the same
    whether it is rendered alone or as part of a sheet.
    """

    voices: Path = field(default_factory=default_voice_dir)
    seed: int = 1860
    download: bool = True

    def _model(self, name, line_id):
        import onnxruntime
        from piper_tts import PiperVoice

        path = Path(self.voices) / f"{name}.onnx"
        if not path.exists():
            if not self.download:
                raise FileNotFoundError(f"Voice {name} is missing from {self.voices}")
            from piper_tts.download_voices import download_voice

            Path(self.voices).mkdir(parents=True, exist_ok=True)
            download_voice(name, Path(self.voices))
        # Piper draws its noise from the session, so the seed must be set before loading.
        onnxruntime.set_seed(self._seed(line_id, name))
        return PiperVoice.load(path)

    def _seed(self, *parts):
        return (self.seed + zlib.crc32("\0".join(parts).encode())) % 2**31

    def script(self, text, voice=DEFAULT_VOICE):
        """The phonetic script a performer would read to say ``text`` backwards."""
        return script(self._model(voice, "script").phonemize(text))

    def speak(self, line, voice=None):
        """Dry speech for ``line`` at the voice's own sample rate."""
        from piper_tts import SynthesisConfig

        model = self._model(voice or line.voice, line.id)
        rate = model.config.sample_rate
        scale = rate / 22050
        config = SynthesisConfig(length_scale=1.18, noise_scale=0.47, noise_w_scale=0.32)
        out = []

        def read(phones):
            wave = model.phoneme_ids_to_audio(model.phonemes_to_ids(phones), config)
            audible = np.flatnonzero(abs(wave) > 0.006)
            if len(audible):
                edge = round(235 * scale)
                wave = wave[max(0, audible[0] - edge) : audible[-1] + edge + 1]
            return wave * signal.windows.tukey(len(wave), 0.025)

        for sentence in model.phonemize(line.text):
            if line.mode != "phonetic_reversal":
                out += [norm(read(sentence)), np.zeros(int(0.27 * rate))]
                continue
            # Read phrase by phrase, as a performer does: each phrase is spoken
            # backwards and its take reversed, and the phrases keep their order.
            for phones, pause in phrases(sentence, line.phrase):
                take = soften(read(flip_phones(phones))[::-1], rate)
                out += [level(take), np.zeros(int(pause * rate))]
        return norm(np.concatenate(out)), rate

    def _texture(self, data, rate, line, pitch, rng):
        dry = signal.resample(data, int(len(data) / 2 ** (pitch / 12)))
        if line.mode == "backwards":
            dry = dry[::-1]
        t = np.arange(round(2.2 * rate)) / rate
        impulse = bandpass(rng.normal(size=len(t)) * np.exp(-3.25 * t), 0, 4200, rate)
        impulse /= np.linalg.norm(impulse)
        if line.mode == "forward":
            wet = signal.fftconvolve(dry, impulse)[: len(dry)]
        else:
            # Reverb on the reversed take puts each tail before its word.
            wet = signal.fftconvolve(dry[::-1], impulse)[: len(dry)][::-1]
        x = dry * (1 - line.wet) + wet * line.wet * 0.74
        x = bandpass(x, *line.band, rate)
        x = norm(x)
        if line.wear:
            ix = np.arange(len(x))
            jitter = line.wear * 0.00693 * rate / (2 * np.pi * 0.4)
            x = np.interp(ix + jitter * np.sin(2 * np.pi * 0.4 * ix / rate), ix, x)
            drive = 1.12 * line.wear
            x = np.tanh(x * drive) / drive
        if line.hiss:
            hiss = bandpass(rng.normal(size=len(x)), 220, 5000, rate)
            x += hiss / np.std(hiss) * line.hiss
        return norm(x)

    def render(self, line):
        """Return the finished master for one line: mono float samples at 44.1 kHz."""
        rng = np.random.default_rng(self._seed(line.id, "texture"))
        track, rate = self.speak(line)
        pad = (round(rate * 7200 / 22050), round(rate * 3600 / 22050))
        mix = self._texture(np.pad(track, pad), rate, line, line.pitch, rng)
        for layer in line.layers:
            other, other_rate = self.speak(line, layer.voice)
            if other_rate != rate:
                raise ValueError(f"{line.id}: layered voices must share one sample rate")
            b = self._texture(np.pad(other, pad), rate, line, layer.pitch, rng)
            delay = round(layer.delay * rate)
            mix = mix + np.pad(b, (delay, max(0, len(mix) - len(b))))[: len(mix)] * layer.gain
        wave = signal.resample_poly(mix, OUTPUT_RATE, rate)
        wave *= signal.windows.tukey(len(wave), 0.06)
        return master(wave)


def master(wave, rate=OUTPUT_RATE, target=-16.0, ceiling=-1.5):
    """Bring a take to the target loudness under a soft sample-peak ceiling."""
    loudness = pyln.Meter(rate).integrated_loudness(wave)
    if not np.isfinite(loudness):
        raise ValueError("The take is silent")
    limit = 10 ** (ceiling / 20)
    return limit * np.tanh(10 ** ((target - loudness) / 20) * wave / limit)


def mirror(audio, rate, band=(220.0, 2600.0), seed=1860):
    """The other side of the tape: the same performance reversed, narrowed and worn.

    ``audio`` is a finished mono master. The result has the same length.
    """
    if audio.ndim != 1 or not np.any(audio):
        raise ValueError("A mirrored tape needs an audible mono master")
    rng = np.random.default_rng(seed)
    low, high = band
    sos = signal.butter(3, [low, high], btype="bandpass", fs=rate, output="sos")
    dry = signal.sosfilt(sos, audio[::-1])
    noise = signal.sosfilt(sos, rng.normal(size=len(dry))) * 0.026
    x = (np.tanh(1.48 * dry) + noise) * signal.windows.tukey(len(dry), 0.01)
    loudness = pyln.Meter(rate).integrated_loudness(x)
    return 0.83 * np.tanh(x * 10 ** ((-16 - loudness) / 20) / 0.83)


def measure(audio, rate=OUTPUT_RATE):
    """Integrated loudness in LUFS and sample peak in dBFS."""
    return (
        float(pyln.Meter(rate).integrated_loudness(audio)),
        float(20 * np.log10(np.max(np.abs(audio)))),
    )


def write(path, audio, rate=OUTPUT_RATE):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, audio, rate, subtype="PCM_16")
    return path
