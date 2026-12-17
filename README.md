# Backspoken

Backspoken generates dialogue that sounds as if it was spoken backwards: the line is read in reverse, phoneme by phoneme, and the recording is then played backwards. The words come out in the right order, but every attack, breath and reverb tail runs the wrong way, and the speech has the slurred, uncanny accent of someone who learned the line by ear.

It is fully automatic. You give it text; it returns a finished 44.1 kHz, 16-bit mono WAV at -16 LUFS. Speech comes from [Piper](https://github.com/OHF-voice/piper1-gpl) voices running locally, so no account or network service is needed after the voice is downloaded.

## Install

```sh
python3 -m venv .venv
.venv/bin/pip install -e .
```

Python 3.10 or later. The first render downloads the Piper voice it needs (about 60 MB each) into `~/.cache/backspoken/voices`. Set `BACKSPOKEN_VOICES` or pass `--voices` to use another folder, and `--offline` to forbid downloads.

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

The same seed always gives the same file, and a line renders identically alone or as part of a sheet. Pass `--seed` for a different performance.

## Sheet format

A sheet is a JSON array. Only `id` and `text` are required.

| Field | Default | Meaning |
| --- | --- | --- |
| `id` | | Output file name, without `.wav` |
| `text` | | The line, in English |
| `mode` | `phonetic_reversal` | `phonetic_reversal` reads backwards and reverses the take. `forward` is natural speech. `backwards` is natural speech played in reverse, for lines that should not be understood |
| `voice` | `en_US-lessac-medium` | Any Piper voice name |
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

- English only. Other Piper languages load, but the reversal rules were tuned on English phonemes.
- Backwards speech is only partly intelligible, as it is with a human performer. Expect listeners to catch roughly half the words without subtitles, and plan to subtitle every line.
- Voices differ a lot in how well they read backwards. See the table below before choosing one.

## Choosing a voice

Piper voices were trained on forward speech, and some cope with reversed phoneme order far better than others. The table shows the word error rate of a speech recogniser (Whisper `small.en`) on 15 dry backwards-spoken lines. Lower is easier to understand; a forward reading scores about 0.01.

| Voice | Word error rate |
| --- | --- |
| `en_US-lessac-medium` (default) | 0.30 |
| `en_US-lessac-high` | 0.31 |
| `en_US-bryce-medium` | 0.38 |
| `en_US-amy-medium` | 0.45 |
| `en_US-hfc_male-medium` | 0.49 |
| `en_US-hfc_female-medium` | 0.49 |
| `en_US-kusal-medium` | 0.53 |
| `en_US-ryan-high` | 0.57 |
| `en_US-joe-medium` | 0.57 |
| `en_US-kristin-medium` | 0.58 |
| `en_GB-alan-medium` | 0.59 |
| `en_US-john-medium` | 0.63 |
| `en_GB-alba-medium` | 0.63 |
| `en_US-ryan-medium` | 0.70 |
| `en_GB-northern_english_male-medium` | 0.74 |
| `en_US-norman-medium` | 0.75 |

Use `pitch` to move a clear voice towards the character you need rather than picking an unclear voice for its timbre.

Reverb is the other large cost. On the same lines with `en_US-bryce-medium`, the error rate rose from 0.32 dry to 0.45 at `wet` 0.12 and above 0.6 at `wet` 0.35 to 0.45. The style does not need it: the strangeness comes from the reversed articulation, so keep `wet` low and avoid layering voices on lines that must be understood.

## Tests

```sh
BACKSPOKEN_VOICES=/path/to/voices PYTHONPATH=src python -m unittest discover -s tests
```

Rendering tests are skipped when the folder does not contain `en_US-lessac-medium`.

## Licence

GPL-3.0-or-later, because Piper is. Generated audio is yours; check the licence of each Piper voice you use.
