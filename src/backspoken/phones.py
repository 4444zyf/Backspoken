"""Reverse a phoneme sequence the way a performer would read it backwards."""

STRESS = ("ˈ", "ˌ")
LENGTH = ("ː", "ˑ")
PUNCTUATION = ".,!?;:"
VOWELS = frozenset("aeiouyɑɐɒæəɘɚɛɜɝɞɪɨɔøœʊʉʌɵɯɤ")
# Seconds of silence a performer leaves after each mark, and between unmarked phrases.
PAUSES = {",": 0.16, ";": 0.2, ":": 0.2}
BREATH = 0.05
STOP = 0.27


def flip_phones(phones):
    """Return the phones of one phrase in reverse speaking order.

    A stress mark moves to the vowel of its syllable and length marks stay
    behind their phone, so the reversed phrase is still pronounceable.
    """
    groups, stress = [], []
    for phone in phones:
        if phone in STRESS:
            stress = [phone]
        elif phone in LENGTH and groups:
            groups[-1].append(phone)
        elif phone == " ":
            groups.append([phone])
            stress = []
        elif phone not in PUNCTUATION:
            if phone in VOWELS:
                groups.append(stress + [phone])
                stress = []
            else:
                groups.append([phone])
    return [p for group in reversed(groups) for p in group] + ["."]


def phrases(sentence, longest=6):
    """Split one sentence into the short phrases a performer reads in one breath.

    Returns ``(phones, pause)`` pairs in speaking order. Phrases end at
    punctuation; longer runs are divided evenly into at most ``longest`` words.
    """
    runs, words, word = [], [], []
    for phone in list(sentence) + ["."]:
        if phone == " " or phone in PUNCTUATION:
            if word:
                words.append(word)
                word = []
            if phone in PUNCTUATION and words:
                runs.append((words, PAUSES.get(phone, STOP)))
                words = []
        else:
            word.append(phone)
    out = []
    for words, pause in runs:
        parts = -(-len(words) // longest)
        for i in range(parts):
            chunk = words[len(words) * i // parts : len(words) * (i + 1) // parts]
            phones = [p for n, w in enumerate(chunk) for p in ([" "] if n else []) + w]
            out.append((phones, pause if i == parts - 1 else BREATH))
    return out


def script(sentences):
    """Join flipped sentences into a readable backwards script, last sentence first."""
    lines = ["".join(flip_phones(sentence)[:-1]).strip() for sentence in reversed(sentences)]
    return " / ".join(line for line in lines if line)
