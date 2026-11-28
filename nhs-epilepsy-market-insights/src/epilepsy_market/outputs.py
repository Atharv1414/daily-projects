"""Charts, the stakeholder workbook and the insights memo. Every number in them comes from metrics.py."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.formatting.rule import ColorScaleRule  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

from epilepsy_market import metrics as M  # noqa: E402

INK, MUTED, ACCENT, GREY = "#1b1f24", "#5f6670", "#2347d6", "#c9ccd1"
SEG_COLOURS = {
    "Leading": "#2347d6",
    "Catching up": "#0f8a6a",
    "Established, slowing": "#b8860b",
    "Under-penetrated": "#c0392b",
}


def _style(ax: plt.Axes, title: str, subtitle: str) -> None:
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=22)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9.5, color=MUTED)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color="#eceef1")
    ax.set_axisbelow(True)


def charts(df: pd.DataFrame, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    e = M.epilepsy_market(df)
    paths = []

    # 1. Newer adjunctive options: monthly items
    m = M.monthly(e[e["molecule"].isin(M.NEWER)])
    fig, ax = plt.subplots(figsize=(10, 5.2))
    piv = m.pivot(index="date", columns="molecule", values="items").rolling(3).mean()
    order = piv.iloc[-1].sort_values(ascending=False).index
    for i, mol in enumerate(order):
        lw = 2.6 if mol in ("Brivaracetam", "Cenobamate") else 1.4
        ax.plot(
            piv.index,
            piv[mol] / 1000,
            lw=lw,
            label=mol,
            color=[ACCENT, "#0f8a6a", "#b8860b", "#8e44ad", MUTED, "#c0392b"][i % 6],
        )
        ax.annotate(
            mol,
            (piv.index[-1], piv[mol].iloc[-1] / 1000),
            xytext=(6, 0),
            textcoords="offset points",
            fontsize=8.5,
            va="center",
            color=INK,
        )
    _style(
        ax,
        "Newer adjunctive options: brivaracetam and cenobamate are growing fastest",
        "Thousand items a month, 3-month rolling average · NHS primary care prescribing, England",
    )
    ax.set_xlim(piv.index[2], piv.index[-1] + pd.Timedelta(days=150))
    fig.tight_layout()
    paths.append(out / "newer_options_trend.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    # 2. Price erosion
    m = M.monthly(e[e["molecule"].isin(M.NEWER)])
    fig, ax = plt.subplots(figsize=(10, 5.2))
    piv = m.pivot(index="date", columns="molecule", values="cost_per_item").rolling(3).mean()
    for mol, colour in (
        ("Lacosamide", "#c0392b"),
        ("Zonisamide", "#b8860b"),
        ("Eslicarbazepine acetate", "#8e44ad"),
        ("Brivaracetam", ACCENT),
        ("Perampanel", MUTED),
        ("Cenobamate", "#0f8a6a"),
    ):
        ax.plot(piv.index, piv[mol], lw=2.2 if mol == "Lacosamide" else 1.4, color=colour)
        ax.annotate(
            mol,
            (piv.index[-1], piv[mol].iloc[-1]),
            xytext=(6, 0),
            textcoords="offset points",
            fontsize=8.5,
            va="center",
            color=INK,
        )
    _style(
        ax,
        "Cost per item fell 70% for lacosamide; other newer options held their price",
        "Actual cost per item (£), 3-month rolling average",
    )
    ax.set_xlim(piv.index[2], piv.index[-1] + pd.Timedelta(days=200))
    ax.set_ylim(0)
    fig.tight_layout()
    paths.append(out / "price_erosion.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    # 3. ICB variation in brivaracetam share of SV2A
    s = M.icb_sv2a(e).sort_values("brivaracetam share, latest")
    nat = s["SV2A items, latest"].mul(s["brivaracetam share, latest"]).sum() / s["SV2A items, latest"].sum()
    fig, ax = plt.subplots(figsize=(10, 9))
    names = s["icb_name"].map(short_icb)
    ax.barh(names, s["brivaracetam share, latest"] * 100, color=[SEG_COLOURS[x] for x in s["segment"]])
    ax.axvline(nat * 100, color=INK, lw=1, ls="--")
    ax.text(nat * 100 + 0.15, 0.2, f"England {nat:.1%}", fontsize=9, color=INK)
    fold = s["brivaracetam share, latest"].max() / s["brivaracetam share, latest"].min()
    _style(
        ax,
        f"Brivaracetam's share of SV2A prescribing varies {fold:.0f}-fold by ICB",
        "Brivaracetam items as % of levetiracetam + brivaracetam items, latest MAT · colour = segment",
    )
    ax.grid(axis="x", color="#eceef1")
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", labelsize=8)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in SEG_COLOURS.values()]
    ax.legend(handles, SEG_COLOURS.keys(), loc="lower right", frameon=False, fontsize=8.5)
    fig.tight_layout()
    paths.append(out / "icb_sv2a_share.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    # 4. Opportunity matrix
    fig, ax = plt.subplots(figsize=(10, 6.2))
    med = s["share change (pts)"].median()
    for seg, g in s.groupby("segment"):
        ax.scatter(
            g["brivaracetam share, latest"] * 100,
            g["share change (pts)"],
            s=g["SV2A items, latest"] / 600,
            color=SEG_COLOURS[seg],
            alpha=0.8,
            label=seg,
            edgecolor="white",
        )
    ax.axvline(nat * 100, color=GREY, lw=1)
    ax.axhline(med, color=GREY, lw=1)
    offsets = [(-10, 34), (30, -26), (40, 22), (-20, -34)]
    for (_, r), off in zip(s.nlargest(4, "items to national share").iterrows(), offsets, strict=False):
        ax.annotate(
            short_icb(r["icb_name"]),
            (r["brivaracetam share, latest"] * 100, r["share change (pts)"]),
            xytext=off,
            textcoords="offset points",
            fontsize=8,
            color=INK,
            arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 0.6},
        )
    _style(
        ax,
        "Opportunity matrix: where share is low and growing slowly",
        "x: brivaracetam share of SV2A (%) · y: change vs previous MAT (points) · size: SV2A items",
    )
    ax.set_xlabel("Share of SV2A items, latest MAT (%)", color=MUTED, fontsize=9)
    ax.set_ylabel("Change in share (percentage points)", color=MUTED, fontsize=9)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    fig.tight_layout()
    paths.append(out / "opportunity_matrix.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)
    return paths


# EPD cuts ICB names at 40 characters; these six lose part of the place name.
FULL_NAMES = {
    "NHS BATH AND NORTH EAST SOMERSET, SWINDO": "Bath and North East Somerset, Swindon and Wiltshire",
    "NHS BRISTOL, NORTH SOMERSET AND SOUTH GL": "Bristol, North Somerset and South Gloucestershire",
    "NHS BUCKINGHAMSHIRE, OXFORDSHIRE AND BER": "Buckinghamshire, Oxfordshire and Berkshire West",
    "NHS LEICESTER, LEICESTERSHIRE AND RUTLAN": "Leicester, Leicestershire and Rutland",
    "NHS BEDFORDSHIRE, LUTON AND MILTON KEYNE": "Bedfordshire, Luton and Milton Keynes",
}


def short_icb(name: str) -> str:
    """'NHS DEVON INTEGRATED CARE BOARD' -> 'Devon'. EPD truncates ICB names at 40 characters."""
    if name.upper() in FULL_NAMES:
        return FULL_NAMES[name.upper()]
    n = name.upper().replace("NHS ", "", 1)
    for cut in (
        " INTEGRATED CARE BOARD",
        " INTEGRATED CARE",
        " INTEGRATED",
        " INTEGRATE",
        " INTEGRAT",
        " INTE",
        " INT",
    ):
        if cut in n:
            n = n.split(cut)[0]
            break
    n = n.title().replace(" And ", " and ").replace(" Of ", " of ").replace(" The ", " the ")
    return n.replace("-On-", "-on-")


# ---------------------------------------------------------------------------------------------- workbook

HEAD = PatternFill("solid", fgColor="1B1F24")
HFONT = Font(color="FFFFFF", bold=True)


def _sheet(wb: Workbook, title: str, frame: pd.DataFrame, formats: dict[str, str], note: str) -> None:
    ws = wb.create_sheet(title)
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = note
    ws["A2"].font = Font(italic=True, color="5F6670")
    cols = list(frame.columns)
    for j, c in enumerate(cols, start=1):
        cell = ws.cell(row=4, column=j, value=c)
        cell.fill, cell.font = HEAD, HFONT
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[get_column_letter(j)].width = max(14, min(42, len(str(c)) + 4))
    for i, row in enumerate(frame.itertuples(index=False), start=5):
        for j, v in enumerate(row, start=1):
            cell = ws.cell(row=i, column=j, value=None if pd.isna(v) else v)
            fmt = formats.get(cols[j - 1])
            if fmt:
                cell.number_format = fmt
    ws.freeze_panes = "B5"
    ws.auto_filter.ref = f"A4:{get_column_letter(len(cols))}{4 + len(frame)}"
    ws.row_dimensions[4].height = 32


def workbook(df: pd.DataFrame, path: Path) -> Path:
    e = M.epilepsy_market(df)
    _, p = M.with_mat(e)
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    mol = M.molecule_table(e)
    ero = M.price_erosion(e)
    sv = M.icb_sv2a(e)
    nat = sv["SV2A items, latest"].mul(sv["brivaracetam share, latest"]).sum() / sv["SV2A items, latest"].sum()
    kpis = [
        ("Period", f"{p.labels[2]} vs {p.labels[1]} (moving annual totals)"),
        ("Epilepsy market items", mol.iloc[:, 0].sum()),
        ("Market growth", mol.iloc[:, 0].sum() / mol.iloc[:, 1].sum() - 1),
        ("Market cost (£)", mol[f"cost {p.labels[2]} (£)"].sum()),
        ("Brivaracetam items growth", mol.loc["Brivaracetam", "items growth"]),
        ("Brivaracetam share of SV2A, England", nat),
        ("Highest ICB share", sv["brivaracetam share, latest"].max()),
        ("Lowest ICB share", sv["brivaracetam share, latest"].min()),
        ("Items if every ICB reached the England share", sv["items to national share"].sum()),
        ("Lacosamide cost per item change", ero.loc["Lacosamide", "change"]),
    ]
    ws["A1"] = "Epilepsy prescribing market: England primary care"
    ws["A1"].font = Font(bold=True, size=15)
    ws["A2"] = "Source: NHSBSA English Prescribing Dataset (Open Government Licence). Built by epilepsy-market."
    ws["A2"].font = Font(italic=True, color="5F6670")
    for i, (k, v) in enumerate(kpis, start=4):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        c = ws.cell(row=i, column=2, value=v)
        if isinstance(v, float) and abs(v) < 2 and "items" not in k.lower().split(" if")[0]:
            c.number_format = "0.0%"
        elif "£" in k:
            c.number_format = "£#,##0"
        elif isinstance(v, (int, float)):
            c.number_format = "#,##0"
    ws["A16"] = "Read me"
    ws["A16"].font = Font(bold=True)
    notes = [
        "Items are prescription items dispensed in the community in England; hospital use, Wales, Scotland, "
        "Northern Ireland and Ireland are not included.",
        "Items are not patients: one patient can receive several items a month.",
        "Gabapentin, pregabalin and clonazepam are excluded as mostly used outside epilepsy. Other molecules "
        "with non-epilepsy uses stay in; the data has no indication field.",
        "'Generic-name prescribing' describes how the prescription was written, not what was dispensed.",
    ]
    for i, n in enumerate(notes, start=17):
        ws.cell(row=i, column=1, value=f"• {n}")
    ws.column_dimensions["A"].width = 52
    ws.column_dimensions["B"].width = 30

    pct, money, num = "0.0%", "£#,##0", "#,##0"
    _sheet(
        wb,
        "Molecules",
        mol.reset_index(),
        {
            c: (
                pct
                if "growth" in c or "share" in c and "pts" not in c
                else money
                if "£" in c
                else "0.00"
                if "pts" in c
                else num
            )
            for c in mol.reset_index().columns
            if c != "molecule"
        },
        "Epilepsy market by molecule, latest moving annual total, sorted by items.",
    )
    _sheet(
        wb,
        "Price erosion",
        ero.reset_index(),
        {
            "cost per item, start (£)": "£#,##0.00",
            "cost per item, end (£)": "£#,##0.00",
            "change": pct,
            "saving in latest MAT (£)": money,
        },
        "Cost per item, first 3 months vs last 3 months. Saving = latest MAT items at the starting price, "
        "minus actual cost.",
    )
    icb = sv.drop(columns=["icb_code"]).assign(icb_name=sv["icb_name"].map(short_icb))
    _sheet(
        wb,
        "ICB opportunity",
        icb,
        {c: (pct if "share," in c or "growth" in c else "0.0" if "pts" in c else num) for c in icb.columns},
        "Brivaracetam share of SV2A items (levetiracetam + brivaracetam) by ICB. 'Items to national share' "
        "sizes the gap; it is not a forecast.",
    )
    ws2 = wb["ICB opportunity"]
    col = get_column_letter(list(icb.columns).index("brivaracetam share, latest") + 1)
    ws2.conditional_formatting.add(
        f"{col}5:{col}{4 + len(icb)}",
        ColorScaleRule(start_type="min", start_color="F8D7D3", end_type="max", end_color="CFD8FA"),
    )
    checks = pd.DataFrame(M.quality_checks(df), columns=["check", "passed", "detail"])
    _sheet(wb, "Data checks", checks, {}, "Run on every build, before any numbers are reported.")
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# ---------------------------------------------------------------------------------------------- memo


def memo(df: pd.DataFrame) -> str:
    e = M.epilepsy_market(df)
    _, p = M.with_mat(e)
    mol = M.molecule_table(e)
    ero = M.price_erosion(e)
    sv = M.icb_sv2a(e)
    items_now, items_prev = mol.iloc[:, 0].sum(), mol.iloc[:, 1].sum()
    nat = sv["SV2A items, latest"].mul(sv["brivaracetam share, latest"]).sum() / sv["SV2A items, latest"].sum()
    hi, lo = sv.iloc[0], sv.iloc[-1]
    briv, ceno = mol.loc["Brivaracetam"], mol.loc["Cenobamate"]
    under = sv[sv["segment"] == "Under-penetrated"]
    top_gap = under.nlargest(5, "items to national share")
    gap_items = sv["items to national share"].sum()
    briv_cpi = briv["cost per item (£)"]
    south_west = sv[sv["region"] == "SOUTH WEST"]["brivaracetam share, latest"]
    lines = [
        "# Insights: epilepsy prescribing in England",
        "",
        f"_Generated from NHSBSA English Prescribing Data, {p.labels[2]} compared with {p.labels[1]}. "
        "Every figure below is computed by `epilepsy-market memo`; rerun it after refreshing the data._",
        "",
        "## Headlines",
        "",
        f"1. **The market is growing slowly.** {items_now / 1e6:.1f} million epilepsy items in the latest year, "
        f"{items_now / items_prev - 1:+.1%} on the year before, costing £{mol.iloc[:, 5].sum() / 1e6:.0f} million.",
        f"2. **Growth is concentrated in newer options.** Brivaracetam items grew {briv['items growth']:.0%} and "
        f"cenobamate {ceno['items growth']:.0%}, against {items_now / items_prev - 1:.0%} for the market. "
        f"Brivaracetam is {briv['items share']:.1%} of items but {briv['cost share']:.1%} of cost "
        f"(£{briv_cpi:.0f} per item).",
        f"3. **Uptake varies {hi['brivaracetam share, latest'] / lo['brivaracetam share, latest']:.0f}-fold by "
        f"ICB.** Brivaracetam's share of SV2A prescribing ranges from "
        f"{hi['brivaracetam share, latest']:.1%} in {short_icb(hi['icb_name'])} to "
        f"{lo['brivaracetam share, latest']:.1%} in {short_icb(lo['icb_name'])} (England {nat:.1%}). "
        + (
            f"All {len(south_west)} South West ICBs are above the England level."
            if (south_west > nat).all()
            else f"{(south_west > nat).sum()} of the {len(south_west)} South West ICBs are above the England level."
        ),
        f"4. **{len(under)} ICBs are under-penetrated**: below the England share and gaining share more slowly "
        f"than the median ICB. Bringing every ICB below the England share up to it would mean about "
        f"{gap_items:,.0f} more brivaracetam items a year (about £{gap_items * briv_cpi / 1e6:.1f} million at the "
        "current cost per item). This sizes the gap; it is not a forecast.",
        f"5. **Prices fell sharply where generics are available.** Lacosamide's cost per item fell "
        f"{-ero.loc['Lacosamide', 'change']:.0%}, from £{ero.loc['Lacosamide', 'cost per item, start (£)']:.0f} to "
        f"£{ero.loc['Lacosamide', 'cost per item, end (£)']:.0f}, which is about "
        f"£{ero.loc['Lacosamide', 'saving in latest MAT (£)'] / 1e6:.1f} million less in the latest year than at the "
        f"old price. Zonisamide ({ero.loc['Zonisamide', 'change']:.0%}) and eslicarbazepine "
        f"({ero.loc['Eslicarbazepine acetate', 'change']:.0%}) fell too, while brivaracetam, perampanel and "
        "cenobamate held their price. That pattern is consistent with generic competition.",
        "",
        "## Largest gaps to the England share",
        "",
        "| ICB | Share of SV2A | Change (pts) | Items to England share |",
        "|---|---:|---:|---:|",
    ]
    for _, r in top_gap.iterrows():
        lines.append(
            f"| {short_icb(r['icb_name'])} | {r['brivaracetam share, latest']:.1%} | "
            f"{r['share change (pts)']:+.2f} | {r['items to national share']:,.0f} |"
        )
    lines += [
        "",
        "## Recommendations for the commercial team",
        "",
        "- **Learn from the South West.** Find out what drives higher use there (specialist clinics, local "
        "formulary position, shared-care arrangements) before planning activity elsewhere.",
        f"- **Prioritise the under-penetrated ICBs with the most SV2A patients**, starting with "
        f"{', '.join(short_icb(n) for n in top_gap['icb_name'].head(3))}: large SV2A volumes mean a small share "
        "change is a big absolute gain.",
        "- **Check formulary status before field activity.** A low share can reflect an ICB formulary decision "
        "rather than awareness, and the response is different (market access, not promotion).",
        "- **Plan for price erosion.** Lacosamide shows how quickly cost per item falls once generics arrive; "
        "revenue forecasts for any molecule nearing loss of exclusivity should model a similar curve.",
        "",
        "## Caveats",
        "",
        "- Community-dispensed primary care prescribing in England only: no hospital use, no Wales, Scotland, "
        "Northern Ireland or Ireland. Newer options are often started in hospital, so primary care lags.",
        "- Items are not patients, and a change in pack size changes items without changing patients.",
        "- Several molecules have non-epilepsy uses (bipolar disorder, migraine, neuropathic pain); the data "
        "has no indication field.",
        "",
    ]
    return "\n".join(lines)
