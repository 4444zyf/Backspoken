"""Speech models that can read a phoneme sequence aloud.

A voice name selects the model: ``kokoro:bm_george`` is a Kokoro voice, and a
bare name such as ``en_US-lessac-medium`` is a Piper voice.
"""

import urllib.request
from pathlib import Path

import numpy as np

KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
_kokoro = {}


class Piper:
    """A Piper voice. Its noise is drawn from the session, so it is loaded once per seed."""

    def __init__(self, name, folder, download, seed):
        import onnxruntime
        from piper_tts import PiperVoice, SynthesisConfig

        path = Path(folder) / f"{name}.onnx"
        if not path.exists():
            if not download:
                raise FileNotFoundError(f"Voice {name} is missing from {folder}")
            from piper_tts.download_voices import download_voice

            Path(folder).mkdir(parents=True, exist_ok=True)
            download_voice(name, Path(folder))
        onnxruntime.set_seed(seed)
        self.model = PiperVoice.load(path)
        self.rate = self.model.config.sample_rate
        self.config = SynthesisConfig(length_scale=1.18, noise_scale=0.47, noise_w_scale=0.32)

    def phonemize(self, text):
        return self.model.phonemize(text)

    def read(self, phones):
        ids = self.model.phonemes_to_ids(phones)
        return self.model.phoneme_ids_to_audio(ids, self.config)


class Kokoro:
    """A Kokoro voice: cleaner than Piper and the same on every run."""

    rate = 24000

    def __init__(self, name, folder, download, seed):
        folder = Path(folder)
        if folder not in _kokoro:
            for file, url in KOKORO_FILES.items():
                if not (folder / file).exists():
                    if not download:
                        raise FileNotFoundError(f"{file} is missing from {folder}")
                    folder.mkdir(parents=True, exist_ok=True)
                    part = folder / (file + ".part")
                    urllib.request.urlretrieve(url, part)
                    part.rename(folder / file)
            from kokoro_onnx import Kokoro as Model

            _kokoro[folder] = Model(*(str(folder / file) for file in KOKORO_FILES))
        self.model = _kokoro[folder]
        if name not in self.model.get_voices():
            raise ValueError(f"Kokoro has no voice named {name}")
        self.name = name

    def phonemize(self, text):
        sentences, phones = [], []
        for phone in self.model.tokenizer.phonemize(text):
            phones.append(phone)
            if phone in ".!?":
                sentences.append(phones)
                phones = []
        return sentences + ([phones] if "".join(phones).strip() else [])

    def read(self, phones):
        text = "".join(phones).strip()
        audio, _ = self.model.create(text, voice=self.name, speed=0.9, is_phonemes=True)
        return np.asarray(audio, dtype=float)


def load(name, folder, download, seed):
    if name.startswith("kokoro:"):
        return Kokoro(name.split(":", 1)[1], folder, download, seed)
    return Piper(name, folder, download, seed)
