// The dashboard's calculations. Mirrors money.py exactly; tests/test_dashboard.py runs both and compares.
// p: assumptions by key; f: facts by key; ctx: { hours: {platform: m hours}, creatorShare: {platform: share} }
(function (root) {
  const PLATFORMS = ["twitch", "youtube", "kick"];

  function split(p, f) {
    const retail = f.day1_retail;
    const tax = retail * p.tax_share;
    const exTax = retail - tax;
    const digital = exTax * p.digital_share;
    const boxed = exTax - digital;
    const storeFees = digital * p.platform_fee;
    const boxedChannel = boxed * (1 - p.physical_keep);
    const takeTwo = exTax - storeFees - boxedChannel;
    const asp = ((1 - p.ultimate_share) * f.price_standard + p.ultimate_share * f.price_ultimate) * p.price_index;
    const units = exTax / asp;
    return {
      retail, tax, storeFees, boxedChannel, takeTwo, asp, units,
      extraDayOneUnits: units - f.prerelease_units,
      takeTwoPerUnit: takeTwo / units,
    };
  }

  function streaming(p, f, ctx) {
    const creators = {}, platforms = {};
    let creatorsTotal = 0, platformsTotal = 0;
    for (const k of PLATFORMS) {
      creators[k] = ctx.hours[k] * p["rate_" + k];
      platforms[k] = creators[k] * (1 - ctx.creatorShare[k]) / ctx.creatorShare[k];
      creatorsTotal += creators[k];
      platformsTotal += platforms[k];
    }
    const topRate = p.youtube_share_top * p.rate_youtube + (1 - p.youtube_share_top) * p.rate_twitch;
    return {
      creators, platforms, creatorsTotal, platformsTotal,
      topStreamer: f.top_streamer_hours * topRate,
      speedDayOne: f.speed_day1_hours * (p.rate_youtube + p.rate_twitch) / 2,
      mediaValue: f.hours_week1 * p.ads_per_hour * p.cpm / 1000,
    };
  }

  function guidance(takeTwo, f, baseline) {
    const impliedLow = f.q3_guide_low - baseline.high;
    const impliedHigh = f.q3_guide_high - baseline.low;
    return { impliedLow, impliedHigh, coverageLow: takeTwo / impliedHigh, coverageHigh: takeTwo / impliedLow };
  }

  const api = { PLATFORMS, split, streaming, guidance };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.GTAModel = api;
})(typeof window !== "undefined" ? window : globalThis);
