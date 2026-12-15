"""Solve a network with the real EPANET 2.2 engine and save the answers as a test fixture.

Needs `pip install wntr six setuptools` (wntr bundles the EPANET library). Only used to refresh
tests/data; the C++ build and tests do not depend on it.

    python tools/epanet_reference.py in.inp out.csv [--pda] [--burst NODE:LPS_PER_SQRT_M]
"""

import argparse
import csv
import tempfile
from pathlib import Path

from wntr.epanet.toolkit import ENepanet

EN_HEAD, EN_FLOW = 10, 8
EN_NODECOUNT, EN_LINKCOUNT = 0, 2


def prepare(source: Path, pda: bool, burst: str | None) -> str:
    text = source.read_text()
    if pda:
        options = (
            "Demand Model PDA\nMinimum Pressure 0\nRequired Pressure 10\nPressure Exponent 0.5\n"
        )
        text = text.replace("[OPTIONS]\n", "[OPTIONS]\n" + options)
    if burst:
        node, extra = burst.split(":")
        head, emitters = text.split("[EMITTERS]\n", 1)
        lines = emitters.split("\n")
        for i, line in enumerate(lines):
            if line.split(" ")[0] == node:
                lines[i] = f"{node} {float(line.split()[1]) + float(extra)}"
                break
        else:
            raise SystemExit(f"{node} has no emitter line")
        text = head + "[EMITTERS]\n" + "\n".join(lines)
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--pda", action="store_true")
    parser.add_argument("--burst")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as folder, args.target.open("w", newline="") as out:
        model = Path(folder) / "model.inp"
        model.write_text(prepare(args.source, args.pda, args.burst))
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["seconds", "kind", "id", "value"])
        en = ENepanet()
        en.ENopen(str(model), str(Path(folder) / "report.txt"), str(Path(folder) / "out.bin"))
        en.ENopenH()
        en.ENinitH(0)
        ids = [en.ENgetnodeid(i + 1) for i in range(en.ENgetcount(EN_NODECOUNT))]
        link_ids = link_names(args.source)
        while True:
            now = en.ENrunH()
            for i, name in enumerate(ids):
                writer.writerow([now, "head", name, f"{en.ENgetnodevalue(i + 1, EN_HEAD):.5f}"])
            for name in link_ids:
                flow = en.ENgetlinkvalue(en.ENgetlinkindex(name), EN_FLOW)
                writer.writerow([now, "flow", name, f"{flow:.5f}"])
            if en.ENnextH() <= 0:
                break
        en.ENcloseH()
        en.ENclose()


def link_names(source: Path) -> list[str]:
    names, section = [], ""
    for line in source.read_text().splitlines():
        words = line.split(";")[0].split()
        if not words:
            continue
        if words[0].startswith("["):
            section = words[0]
        elif section in ("[PIPES]", "[PUMPS]", "[VALVES]"):
            names.append(words[0])
    return names


if __name__ == "__main__":
    main()
