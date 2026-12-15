"""Command line for backspoken."""

import argparse
import json
import sys
from pathlib import Path

from .engine import DEFAULT_VOICE, MODES, Line, Studio, default_voice_dir, measure, mirror, write


def load_sheet(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("A sheet is a JSON array with at least one line")
    lines = [Line.from_dict(item) for item in data]
    if len({line.id for line in lines}) != len(lines):
        raise ValueError("Line ids must be unique")
    return lines


def report(path, audio):
    loudness, peak = measure(audio)
    print(f"{path}  {len(audio) / 44100:.2f} s  {loudness:.1f} LUFS  {peak:.1f} dBFS", flush=True)


def parser():
    p = argparse.ArgumentParser(
        prog="backspoken",
        description="Generate dialogue that is read backwards and then played in reverse.",
    )
    p.add_argument(
        "--voices",
        type=Path,
        default=default_voice_dir(),
        help="folder of Piper voices; missing voices are downloaded here (default: %(default)s)",
    )
    p.add_argument("--seed", type=int, default=1860, help="change to get a different performance")
    p.add_argument("--offline", action="store_true", help="never download a missing voice")
    commands = p.add_subparsers(dest="command", required=True)

    say = commands.add_parser("say", help="render one line to a WAV file")
    say.add_argument("text")
    say.add_argument("-o", "--out", type=Path, default=Path("backspoken.wav"))
    say.add_argument("--mode", choices=MODES, default="phonetic_reversal")
    say.add_argument("--voice", default=DEFAULT_VOICE)
    say.add_argument("--pitch", type=float, default=-2.0, help="semitones")
    say.add_argument("--wet", type=float, default=0.35, help="reverb share, 0 to 1")
    say.add_argument("--band", type=float, nargs=2, default=(220.0, 3400.0), metavar=("LOW", "HIGH"))

    render = commands.add_parser("render", help="render every line of a JSON sheet")
    render.add_argument("sheet", type=Path)
    render.add_argument("-o", "--out", type=Path, default=Path("out"))
    render.add_argument("--only", nargs="+", metavar="ID", help="render only these lines")

    text = commands.add_parser("script", help="print the phonetic script of a line read backwards")
    text.add_argument("text")
    text.add_argument("--voice", default=DEFAULT_VOICE)

    flip = commands.add_parser("mirror", help="make the reversed, worn copy of a finished master")
    flip.add_argument("master", type=Path)
    flip.add_argument("-o", "--out", type=Path, required=True)
    flip.add_argument("--band", type=float, nargs=2, default=(220.0, 2600.0), metavar=("LOW", "HIGH"))
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    studio = Studio(voices=args.voices, seed=args.seed, download=not args.offline)
    try:
        if args.command == "say":
            line = Line(
                id=args.out.stem,
                text=args.text,
                mode=args.mode,
                voice=args.voice,
                pitch=args.pitch,
                wet=args.wet,
                band=tuple(args.band),
            )
            audio = studio.render(line)
            report(write(args.out, audio), audio)
        elif args.command == "render":
            lines = load_sheet(args.sheet)
            if args.only:
                missing = set(args.only) - {line.id for line in lines}
                if missing:
                    raise ValueError("Not in the sheet: " + ", ".join(sorted(missing)))
                lines = [line for line in lines if line.id in args.only]
            for line in lines:
                audio = studio.render(line)
                report(write(args.out / (line.id + ".wav"), audio), audio)
        elif args.command == "script":
            print(studio.script(args.text, args.voice))
        else:
            import soundfile

            audio, rate = soundfile.read(args.master)
            result = mirror(audio, rate, tuple(args.band), args.seed)
            write(args.out, result, rate)
            print(args.out)
    except (ValueError, FileNotFoundError) as error:
        sys.exit("backspoken: " + str(error))
