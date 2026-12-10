/*
 * The dashboard's arithmetic. The same definitions as semantic.py, for data already in the page.
 * tests/test_dashboard.py runs this file in Node and compares it with the semantic layer.
 */
const sumOf = (rows, key) => rows.reduce((total, row) => total + row[key], 0);

const DRIVERS = [
  ["new_lending", "New lending"],
  ["repaid", "Repaid"],
  ["exposure", "Balances and time"],
  ["stage_transfer", "Stage transfers"],
  ["risk_grade", "Risk grades"],
  ["model_change", "New model version"],
  ["economic_scenarios", "Economic outlook"],
  ["overlay", "Overlays"],
  ["written_off", "Used by write-offs"],
];

function select(rows, f, { from = f.from, to = f.to } = {}) {
  return rows.filter(
    (r) =>
      (!f.brand || r.brand === f.brand) &&
      (!f.product || r.product === f.product) &&
      (r.month_end === undefined || (r.month_end >= from && r.month_end <= to)),
  );
}

/** Headline figures for the filters in `f`: balances at f.to, flows from f.from to f.to. */
function headline(data, f) {
  const at = select(data.position, f, { from: f.to });
  const period = select(data.position, f);
  const flow = select(data.movement, f);
  const balance = sumOf(at, "balance");
  const allowance = sumOf(at, "total_ecl");
  const inStage = (n) => sumOf(at.filter((r) => r.stage === n), "balance");
  const charge = sumOf(flow, "impairment_charge");
  return {
    balance,
    allowance,
    overlay: sumOf(at, "overlay_ecl"),
    coverage: allowance / balance,
    stage2_share: inStage(2) / balance,
    stage3_share: inStage(3) / balance,
    arrears_share: sumOf(at, "balance_30dpd") / balance,
    impairment_charge: charge,
    write_offs: sumOf(flow, "balance_written_off"),
    cost_of_risk: (12 * charge) / sumOf(period, "balance"),
  };
}

/** Opening allowance, each driver over the period, closing allowance. */
function waterfall(data, f) {
  const rows = select(data.movement, f);
  const first = rows.reduce((m, r) => (r.month_end < m ? r.month_end : m), "9999");
  const last = rows.reduce((m, r) => (r.month_end > m ? r.month_end : m), "");
  return {
    opening: sumOf(rows.filter((r) => r.month_end === first), "opening_ecl"),
    steps: DRIVERS.map(([key, label]) => ({ key, label, value: sumOf(rows, key) })),
    closing: sumOf(rows.filter((r) => r.month_end === last), "closing_ecl"),
  };
}

/** Average monthly share of each stage's balance that moved to each state. */
function migration(data, f) {
  const rows = select(data.migration, f);
  const to = ["Stage 1", "Stage 2", "Stage 3", "Repaid", "Written off"];
  return ["Stage 1", "Stage 2", "Stage 3"].map((from) => {
    const mine = rows.filter((r) => r.from_state === from);
    const total = sumOf(mine, "balance");
    return {
      from,
      total,
      cells: to.map((state) => ({
        to: state,
        share: total ? sumOf(mine.filter((r) => r.to_state === state), "balance") / total : 0,
      })),
    };
  });
}

/** Cumulative default rate by months on book, one curve per quarter of lending. */
function vintages(data, f) {
  const curves = new Map();
  for (const r of select(data.vintage, f)) {
    const points = curves.get(r.cohort) ?? new Map();
    const p = points.get(r.months_on_book) ?? { lent: 0, defaulted: 0 };
    p.lent += r.lent_accounts;
    p.defaulted += r.defaulted_accounts;
    curves.set(r.cohort, points.set(r.months_on_book, p));
  }
  return [...curves]
    .sort(([a], [b]) => (a < b ? -1 : 1))
    .map(([cohort, points]) => ({
      cohort,
      lent: points.get(0)?.lent ?? 0,
      points: [...points].sort(([a], [b]) => a - b).map(([x, p]) => ({ x, y: p.defaulted / p.lent })),
    }));
}

/** 95% Wilson interval for a rate. */
function wilson(k, n, z = 1.959964) {
  if (!n) return [0, 1];
  const p = k / n;
  const d = 1 + (z * z) / n;
  const centre = (p + (z * z) / (2 * n)) / d;
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / d;
  return [centre - half, centre + half];
}

/** Predicted and actual default rates by product, for each observation date. */
function calibration(data, f) {
  const groups = new Map();
  for (const r of select(data.calibration, f)) {
    const key = `${r.observed_at}|${r.product}`;
    const g = groups.get(key) ?? { observed_at: r.observed_at, model: r.model_version, product: r.product, n: 0, expected: 0, actual: 0 };
    g.n += r.accounts;
    g.expected += r.predicted_defaults;
    g.actual += r.actual_defaults;
    groups.set(key, g);
  }
  return [...groups.values()].map((g) => {
    const [low, high] = wilson(g.actual, g.n);
    const predicted = g.expected / g.n;
    const verdict = predicted < low ? "too low" : predicted > high ? "too high" : "in line";
    return { ...g, predicted, rate: g.actual / g.n, low, high, verdict };
  });
}

if (typeof module !== "undefined") {
  module.exports = { headline, waterfall, migration, vintages, calibration, wilson, DRIVERS };
}
