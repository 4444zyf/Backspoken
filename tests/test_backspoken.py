import os
import tempfile
import unittest
from pathlib import Path

import numpy as np

from backspoken import DEFAULT_VOICE, Line, Studio, flip_phones, measure, mirror, phrases, script
from backspoken.cli import load_sheet, main

VOICES = Path(os.environ.get("BACKSPOKEN_VOICES", ""))
HAS_VOICE = (VOICES / (DEFAULT_VOICE + ".onnx")).is_file()


class Phones(unittest.TestCase):
    def test_marks_stay_with_their_phone(self):
        self.assertEqual(flip_phones(["h", "ˈ", "i", "ː", "ə", "?"]), ["ə", "ˈ", "i", "ː", "h", "."])

    def test_stress_moves_to_the_vowel_of_its_syllable(self):
        self.assertEqual(flip_phones(list("ˈbɒt əl")), list("lə tˈɒb."))

    def test_phrases_end_at_punctuation_and_split_evenly(self):
        parts = phrases(list("a b c d e f g, h."), longest=4)
        self.assertEqual(["".join(p) for p, _ in parts], ["a b c", "d e f g", "h"])
        pauses = [pause for _, pause in parts]
        self.assertLess(pauses[0], pauses[1])
        self.assertLess(pauses[1], pauses[2])

    def test_words_and_sentences_are_read_last_first(self):
        self.assertEqual(script([["a", "b", " ", "c", "."], ["d", "e", "!"]]), "ed / c ba")


class Lines(unittest.TestCase):
    def test_rejects_bad_treatment(self):
        for bad in (
            {"mode": "sideways"},
            {"wet": 2},
            {"band": (500, 100)},
            {"text": " "},
            {"phrase": 0},
        ):
            with self.assertRaises(ValueError):
                Line(**{"id": "x", "text": "Wait.", **bad})
        with self.assertRaises(ValueError):
            Line.from_dict({"id": "x", "text": "Wait.", "en": "Wait."})

    def test_example_sheet_loads(self):
        lines = load_sheet(Path(__file__).parents[1] / "examples/sheet.json")
        self.assertEqual([line.mode for line in lines], ["phonetic_reversal", "forward", "backwards"])
        self.assertEqual(lines[2].layers[0].voice, "en_US-amy-medium")


class Mirror(unittest.TestCase):
    def test_same_length_reversed_and_limited(self):
        rate = 44100
        t = np.arange(rate * 2) / rate
        tone = 0.3 * np.sin(2 * np.pi * 440 * t) * (t < 1)
        out = mirror(tone, rate)
        self.assertEqual(len(out), len(tone))
        self.assertGreater(np.abs(out[rate:]).mean(), 5 * np.abs(out[:rate]).mean())
        self.assertLessEqual(np.abs(out).max(), 0.83)
        with self.assertRaises(ValueError):
            mirror(np.zeros(rate), rate)


@unittest.skipUnless(HAS_VOICE, "set BACKSPOKEN_VOICES to a folder with " + DEFAULT_VOICE)
class Render(unittest.TestCase):
    def setUp(self):
        self.studio = Studio(voices=VOICES, download=False)

    def test_master_is_reproducible_and_within_delivery_limits(self):
        line = Line(id="t", text="Why am I still here?")
        first = self.studio.render(line)
        self.assertTrue(np.array_equal(first, self.studio.render(line)))
        loudness, peak = measure(first)
        self.assertLess(abs(loudness + 16), 1.5)
        self.assertLess(peak, -1.49)
        self.assertGreater(len(first) / 44100, 1.5)
        other = Studio(voices=VOICES, download=False, seed=7).render(line)
        self.assertFalse(np.array_equal(first, other))

    def test_backwards_mode_is_not_the_forward_take(self):
        text = "Play it backwards here."
        forward = self.studio.render(Line(id="t", text=text, mode="forward"))
        backwards = self.studio.render(Line(id="t", text=text, mode="backwards"))
        self.assertEqual(len(forward), len(backwards))
        self.assertFalse(np.allclose(forward, backwards))

    def test_reversed_reading_contains_no_forward_take(self):
        line = Line(id="t", text="Keep the door shut.")
        reversed_read, _ = self.studio.speak(line)
        forward, _ = self.studio.speak(Line(id="t", text=line.text, mode="forward"))
        size = min(len(reversed_read), len(forward))
        match = abs(np.corrcoef(reversed_read[:size], forward[:size])[0, 1])
        self.assertLess(match, 0.1)

    def test_command_line_writes_a_wav(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "a.wav"
            main(["--voices", str(VOICES), "--offline", "say", "Wait.", "-o", str(out)])
            self.assertEqual(out.read_bytes()[:4], b"RIFF")


if __name__ == "__main__":
    unittest.main()
