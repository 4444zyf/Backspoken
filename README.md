# Backspoken

Backspoken generates dialogue that sounds as if it was spoken backwards: the line is read in reverse, phoneme by phoneme, and the recording is then played backwards. The words come out in the right order, but every attack, breath and reverb tail runs the wrong way, and the speech has the slurred, uncanny accent of someone who learned the line by ear.

It is fully automatic. You give it text; it returns a finished 44.1 kHz, 16-bit mono WAV at -16 LUFS. Speech comes from [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) or [Piper](https://github.com/OHF-voice/piper1-gpl) voices running locally, so no account or network service is needed after the model is downloaded.

## Install

```sh
python3 -m venv .venv
.venv/bin/pip install -e .
```

Python 3.10 or later. The first render downloads the model it needs into `~/.cache/backspoken/voices`: about 350 MB once for all Kokoro voices, or about 60 MB for each Piper voice. Set `BACKSPOKEN_VOICES` or pass `--voices` to use another folder, and `--offline` to forbid downloads.

## Use

Render one line:

```sh
backspoken say "We drank from the same bottle. Why am I still here?" -o mirror.wav
```

Render a whole sheet:

```sh
backspoken render examples/sheet.json -o out
backspoken render examples/sheet.json -o out --only tape
```

Other commands:

```sh
backspoken script "Why am I still here?"      # the phonetic script, read backwards
backspoken mirror out/tape.wav -o tape-b.wav  # the reversed, worn copy of a master
```

The same seed always gives the same file, and a line renders identically alone or as part of a sheet. With Piper voices, pass `--seed` for a different performance; Kokoro voices read a line the same way every time.

## Sheet format

A sheet is a JSON array. Only `id` and `text` are required.

| Field | Default | Meaning |
| --- | --- | --- |
| `id` | | Output file name, without `.wav` |
| `text` | | The line, in English |
| `mode` | `phonetic_reversal` | `phonetic_reversal` reads backwards and reverses the take. `forward` is natural speech. `backwards` is natural speech played in reverse, for lines that should not be understood |
| `voice` | `kokoro:bm_george` | `kokoro:<name>` for a Kokoro voice, or a Piper voice name such as `en_US-lessac-medium` |
| `pitch` | `-2` | Semitones |
| `wet` | `0.12` | Reverb share, 0 to 1. Outside `forward` mode the reverb precedes each word |
| `band` | `[150, 7000]` | High-pass and low-pass corners in Hz |
| `hiss` | `0` | Tape noise level; `0.003` is a quiet bed, `0.02` a worn tape |
| `wear` | `0` | Tape flutter and saturation, 0 to 1 |
| `phrase` | `6` | Longest run of words read backwards in one breath |
| `layers` | `[]` | Extra performers under the main voice: `{ "voice", "pitch", "gain", "delay" }`, delay in seconds |

## Python

```python
from backspoken import Line, Studio, write

studio = Studio()
audio = studio.render(Line(id="mirror", text="Why am I still here?"))
write("mirror.wav", audio)
```

`Studio.speak(line)` returns the dry take before any tape treatment, and `mirror(audio, rate)` makes the reversed tape copy.

## How it works

1. The line is turned into phonemes and split into short phrases, at punctuation and every few words, the way a performer would learn it.
2. Each phrase is reversed phoneme by phoneme and spoken by the voice in that reversed order. Stress and length marks stay with their vowels.
3. Each spoken phrase is reversed in time and the phrases are joined in their original order. Stop bursts that the reversal leaves stranded as clicks are softened.
4. Reverb is applied to the time-reversed take and turned back, so every tail leads into its word. Pitch shift and band-pass follow, then optional tape flutter, saturation and hiss, then loudness mastering.

No forward reading is mixed in. What you hear is only the reversed performance.

## Limits

- English only. Voices for other languages load, but the reversal rules were tuned on English phonemes.
- Backwards speech is only partly intelligible, as it is with a human performer. Expect listeners to catch roughly half the words without subtitles, and plan to subtitle every line.
- Voices differ a lot in how well they read backwards. See the table below before choosing one.

## Choosing a voice

Speech models are trained on forward speech, and voices differ a lot in how well they cope with reversed phoneme order. The figures below come from 8 to 15 dry backwards-spoken lines. Word error rate is from a speech recogniser (Whisper `small.en`): lower is easier to understand, a forward reading scores about 0.01, and repeated runs vary by about 0.1. Harmonic clarity is the median harmonics-to-noise ratio of the voiced frames: higher is a cleaner, less hoarse voice.

| Voice | Word error rate | Harmonic clarity |
| --- | --- | --- |
| `kokoro:bm_george` (default) | 0.37 | 14.9 dB |
| `kokoro:bf_emma` | 0.38 | 12.4 dB |
| `kokoro:af_heart` | 0.39 | 12.1 dB |
| `kokoro:am_fenrir` | 0.39 | 11.0 dB |
| `kokoro:am_michael` | 0.44 | 9.8 dB |
| `en_US-lessac-medium` | 0.30 | 13.7 dB |
| `en_US-bryce-medium` | 0.32 to 0.38 | 10.7 dB |
| `en_US-amy-medium` | 0.45 | |
| `en_GB-alan-medium` | 0.59 | |
| `en_US-ryan-medium` | 0.70 | |

Kokoro voices also leave far fewer stray clicks than Piper voices. Use `pitch` to move a clear voice towards the character you need rather than picking an unclear voice for its timbre.

Cloud voices driven by a language model were tried and rejected: given a reversed phoneme sequence they drift back towards plausible English, and the reversed take is no longer the line.

Reverb is the other large cost. On the same lines with `en_US-bryce-medium`, the error rate rose from 0.32 dry to 0.45 at `wet` 0.12 and above 0.6 at `wet` 0.35 to 0.45. The style does not need it: the strangeness comes from the reversed articulation, so keep `wet` low and avoid layering voices on lines that must be understood.

## Tests

```sh
BACKSPOKEN_VOICES=/path/to/voices PYTHONPATH=src python -m unittest discover -s tests
```

Rendering tests are skipped when the folder does not contain the Kokoro model.

## Licence

GPL-3.0-or-later, because Piper is. Generated audio is yours; check the licence of each voice you use. Kokoro and its voices are Apache-2.0.
