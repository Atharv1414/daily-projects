"""failure-demand summary | build | sample"""

from __future__ import annotations

import argparse
from pathlib import Path

from . import config as c
from .pipeline import Results, run

PROJECT = Path(__file__).resolve().parents[2]


def money(x: float) -> str:
    sign = "-" if x < 0 else ""
    x = abs(x)
    return f"{sign}£{x / 1e6:.2f}m" if x >= 999_500 else f"{sign}£{x / 1e3:.0f}k"


def summary(r: Results) -> str:
    s, p = r.summary, r.pilot
    lines = [
        f"{s.contacts:,} contacts, {s.problems:,} problems, "
        f"repeats linked within {r.window.days} days",
        f"  linkage against the planted truth: precision {r.score.precision:.0%}, "
        f"recall {r.score.recall:.0%}",
        f"  failure demand: {s.failure_share:.0%} of contacts with a known cause",
        f"  settled at the first contact: advisers say {s.marked_resolved:.0%}, "
        f"customers show {s.settled_first_time:.0%}",
        "",
        "Pilot of case ownership (6 teams against 18)",
        f"  came back: {p.repeat_pilot:.1%} against {p.repeat_control:.1%}, "
        f"ratio {p.ratio:.2f} (95% CI {p.low:.2f} to {p.high:.2f})",
        f"  handling time: {p.time_ratio - 1:+.1%} "
        f"({p.time_low - 1:+.1%} to {p.time_high - 1:+.1%})",
        "",
        f"Advisers needed today: {r.base.staff:.1f} full time",
        "",
        "option               workload   staff      NPV   shortcut NPV    IRR   payback   "
        "pays   best",
    ]
    risk = r.risk.table
    for i, o in r.options.iterrows():
        irr = "none" if o["irr"] is None or o["irr"] != o["irr"] else f"{o['irr']:.0%}"
        back = "never" if o["payback"] != o["payback"] else f"{o['payback']:.0f} mo"
        lines.append(
            f"{o['name']:<20} {-o['workload_cut']:8.1%} {-o['staff_released']:7.1f} "
            f"{money(o['npv']):>8} {money(r.shortcut[i]):>14} {irr:>6} {back:>9} "
            f"{risk.loc[i, 'pays']:6.0%} {risk.loc[i, 'best']:6.0%}"
        )
    even = "n/a" if r.break_even is None else f"{r.break_even:.0%}"
    verdict = "do nothing. No option is worth its cost on average."
    if r.recommended:
        verdict = f"{r.recommended.name}. It breaks even at {even} of the expected effect."
    lines += ["", f"Recommended: {verdict}"]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(prog="failure-demand")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("summary", help="headline numbers")
    commands.add_parser("build", help="regenerate docs/ from the data")
    sample = commands.add_parser("sample", help="write some raw rows to data/")
    sample.add_argument("--rows", type=int, default=400)
    args = parser.parse_args()
    if args.command == "sample":
        from . import datagen

        raw = datagen.export(datagen.generate(20_000, c.SEED), c.SEED).drop(columns="problem")
        target = PROJECT / "data" / "sample_contacts.csv"
        target.parent.mkdir(exist_ok=True)
        raw.head(args.rows).to_csv(target, index=False)
        print(f"Wrote {args.rows} rows to {target}")
        return
    results = run()
    print(summary(results))
    if args.command == "build":
        from .report import write_all

        for path in write_all(results, PROJECT / "docs"):
            print("Wrote", path.relative_to(PROJECT))


if __name__ == "__main__":
    main()
