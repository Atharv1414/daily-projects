// The cohort model in JavaScript, so the scenario planner recomputes in the browser.
// A line-by-line port of simulate() in model.py; tests/test_dashboard.py runs both and requires the same answer.
(function (root) {
  "use strict";

  function daysIn(month) {
    const [y, m] = month.split("-").map(Number);
    return new Date(Date.UTC(y, m, 0)).getUTCDate();
  }

  function weights(stock, profile, focus, band) {
    const w = new Array(stock.length).fill(0);
    if (focus === "as_today") {
      for (let k = 0; k < stock.length; k++) w[k] = stock[k] * profile[k];
    } else if (focus === "about_to_breach") {
      for (let k = band.breach[0]; k < band.breach[1]; k++) w[k] = stock[k];
    } else {
      for (let k = band.long; k < stock.length; k++) w[k] = stock[k];
    }
    let total = 0;
    for (const v of w) total += v;
    return total > 0 ? w.map((v) => v / total) : w;
  }

  function take(stock, w0, volume) {
    const n = stock.length;
    const tk = new Array(n).fill(0);
    let left = volume;
    let w = w0.slice();
    for (let it = 0; it < 4; it++) {
      let ws = 0;
      for (const v of w) ws += v;
      if (left <= 1e-9 || ws <= 0) break;
      const next = new Array(n).fill(0);
      let got = 0;
      for (let k = 0; k < n; k++) {
        const want = (left * w[k]) / ws;
        const room = stock[k] - tk[k];
        const g = Math.min(want, room);
        tk[k] += g;
        got += g;
        next[k] = room - g > 1e-9 ? w[k] : 0;
      }
      left -= got;
      w = next;
    }
    return tk;
  }

  function median(stock) {
    let total = 0;
    for (const v of stock) total += v;
    const half = total / 2;
    let c = 0;
    for (let k = 0; k < stock.length; k++) {
      const before = c;
      c += stock[k];
      if (c >= half) return k + (half - before) / stock[k];
    }
    return stock.length;
  }

  // m: {start, profile, stay, months, inflow, exits, band: {breach: [12, 18], long: 40, validation_from: 12}}
  // s: {extra_activity, focus, demand_change, validation}
  function simulate(m, s) {
    let stock = m.start.slice();
    const n = stock.length;
    if (s.validation) {
      for (let k = m.band.validation_from; k < n; k++) stock[k] -= stock[k] * s.validation;
    }
    const out = { months: [], pct_18: [], waiting: [], over_52: [], median: [] };
    let carry = 0;
    for (let i = 0; i < m.months.length; i++) {
      const weeks = daysIn(m.months[i]) / 7 + carry;
      const steps = Math.round(weeks);
      carry = weeks - steps;
      const referrals = m.inflow[i] * (1 + s.demand_change);
      const weekOut = Math.max(m.exits[i] - referrals * (1 - m.stay), 0) / steps;
      const weekExtra = (m.exits[i] * s.extra_activity) / steps;
      for (let st = 0; st < steps; st++) {
        let r = take(stock, weights(stock, m.profile, "as_today", m.band), weekOut);
        for (let k = 0; k < n; k++) stock[k] -= r[k];
        if (weekExtra) {
          r = take(stock, weights(stock, m.profile, s.focus, m.band), weekExtra);
          for (let k = 0; k < n; k++) stock[k] -= r[k];
        }
        const aged = new Array(n).fill(0);
        for (let k = 1; k < n; k++) aged[k] = stock[k - 1];
        aged[n - 1] += stock[n - 1];
        stock = aged;
      }
      for (let k = 0; k < steps; k++) stock[k] += (referrals * m.stay) / steps;
      let total = 0, under = 0, over52 = 0;
      for (let k = 0; k < n; k++) {
        total += stock[k];
        if (k < 18) under += stock[k];
        if (k >= 52) over52 += stock[k];
      }
      out.months.push(m.months[i]);
      out.pct_18.push(under / total);
      out.waiting.push(total);
      out.over_52.push(over52);
      out.median.push(median(stock));
    }
    return out;
  }

  function at(res, month) {
    const i = res.months.indexOf(month);
    return { pct_18: res.pct_18[i], waiting: res.waiting[i], over_52: res.over_52[i] };
  }

  // Smallest extra activity that reaches `target` by `end` (bisection, as required_activity in model.py).
  function required(m, focus, target, end, extra) {
    const run = (x) => at(simulate(m, Object.assign({ demand_change: 0, validation: 0 }, extra || {},
      { extra_activity: x, focus: focus })), end).pct_18;
    let lo = 0, hi = 1;
    if (run(hi) < target) return Infinity;
    for (let i = 0; i < 30; i++) {
      const mid = (lo + hi) / 2;
      if (run(mid) >= target) hi = mid; else lo = mid;
    }
    return hi;
  }

  function cost(m, s, c) {
    let exitsTotal = 0, inflowTotal = 0;
    for (const v of m.exits) exitsTotal += v;
    for (const v of m.inflow) inflowTotal += v;
    const perPathway = c.admitted_share * c.cost_admitted + (1 - c.admitted_share) * c.cost_non_admitted;
    const extra = s.extra_activity * exitsTotal;
    let total = extra * perPathway;
    if (s.validation) total += c.reviewed * c.validation_cost;
    if (s.demand_change < 0) total += -s.demand_change * inflowTotal * c.demand_cost;
    return { extra: extra, cost: total };
  }

  const api = { simulate: simulate, required: required, cost: cost, at: at, median: median };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.RTTModel = api;
})(this);
