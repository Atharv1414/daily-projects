"""Command line: ask the shipped model, or rebuild everything from nothing."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import store
from .compress import Recipe, compress
from .data import CODE_WORDS, Line, training_lines
from .evaluate import ask
from .guard import names_known_goods
from .model import Config, Model
from .quantise import Scheme
from .tariff import NO_ORIGIN
from .vocab import sequences

ROOT = Path(__file__).resolve().parents[2]
FULL, SMALL, METRICS = (
    Path("build/full.npz"),
    ROOT / "artifacts/model-small.npz",
    ROOT / "artifacts/metrics.json",
)
EXAMPLES = (
    "24x womens merino wool trousers navy made in italy",
    "lthr wallet black gift box coo in",
    "5kg sack green tea shipped via germany",
    "floral print poly duvet cvoer made in china",
    "assorted garden tools",
)


def show(model: Model, texts: list[str], threshold: float) -> None:
    answers = ask(model, [Line(t, "", "") for t in texts])
    for text, answer, sure in zip(texts, answers.texts, answers.confidence, strict=True):
        code, origin = answer[:6], answer[6:]
        said = "not stated" if origin == NO_ORIGIN else origin
        if not names_known_goods(text):
            verdict = "send to a person, goods not recognised"
        elif sure < threshold or code not in CODE_WORDS:
            verdict = "send to a person, not sure enough"
        else:
            verdict = "accept"
        words = CODE_WORDS.get(code, "no such code")
        print(f"{text}\n  {code}  {words}, origin {said}, {sure:.1%} sure: {verdict}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="customs-quant", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("ask", help="write the code and origin for invoice lines")
    one.add_argument("lines", nargs="*", help="invoice lines; leave out for five examples")
    one.add_argument("--model", type=Path, default=SMALL)
    fit = commands.add_parser(
        "train", help="train the 32-bit model (needs PyTorch, about five minutes)"
    )
    fit.add_argument("--steps", type=int, default=2600)
    commands.add_parser(
        "sweep", help="compare every recipe, then save the figures and the small model"
    )
    commands.add_parser("speed", help="time one answer")
    commands.add_parser("charts", help="draw the figures again from the saved numbers")
    args = parser.parse_args(argv)
    try:
        if args.command == "ask":
            threshold = json.loads(METRICS.read_text())["threshold"]
            show(store.load(args.model), args.lines or list(EXAMPLES), threshold)
        elif args.command == "train":
            from .train import train

            size = store.save(train(Config(), steps=args.steps), FULL)
            print(f"Saved {FULL} ({size / 1024:,.0f} KB)")
        elif args.command == "sweep":
            sweep()
        elif args.command == "speed":
            from . import experiment

            print(json.dumps(experiment.speed(store.load(FULL), store.load(SMALL)), indent=2))
        else:
            draw()
    except store.DamagedModel as error:
        print(f"{error}. Run 'customs-quant train' to make the full model.", file=sys.stderr)
        return 1
    return 0


def sweep() -> None:
    from . import experiment

    model = store.load(FULL)
    metrics = experiment.run(model)
    print("How many calibration lines are enough")
    metrics["calibration_study"] = experiment.calibration_study(model)
    best = Recipe(metrics["shipped"], Scheme(4), "gptq", tuple(metrics["lean_bits"].items()))
    lines = sequences(training_lines(metrics["calibration_lines"], experiment.CALIBRATION_SEED))
    metrics["file_bytes"] = store.save(compress(model, best, lines), SMALL)
    metrics["speed_ms"] = experiment.speed(model, store.load(SMALL))
    METRICS.write_text(json.dumps(metrics, indent=1) + "\n")
    draw()


def draw() -> None:
    from .charts import draw_all

    for path in draw_all(json.loads(METRICS.read_text()), ROOT / "docs"):
        print(f"Drew {path.name}")


if __name__ == "__main__":
    raise SystemExit(main())
