"""A second, independent impairment calculation in NumPy, straight from the raw extracts.

It shares no code with the SQL. If the two agree on every account, a mistake would have to have
been made twice in different languages.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .generator import CCF, PRODUCTS, Extracts


def clean_ledger(extracts: Extracts) -> pd.DataFrame:
    ledger = extracts.ledger
    ledger = ledger[ledger["balance"] >= 0]
    ledger = ledger[ledger["account_id"].isin(extracts.accounts["account_id"])]
    ledger = ledger.sort_values(["account_id", "month_end", "load_seq"])
    ledger = ledger.drop_duplicates(["account_id", "month_end"], keep="last")
    return ledger.assign(days_past_due=ledger["days_past_due"].fillna(0))


def expected_losses(extracts: Extracts, month: pd.Timestamp) -> pd.DataFrame:
    """Stage and allowance of every account at one month end."""
    ledger = clean_ledger(extracts)
    months = np.sort(ledger["month_end"].unique())
    at = int(np.searchsorted(months, np.datetime64(month)))
    recent = ledger[ledger["month_end"].isin(months[max(0, at - 3) : at + 1])]
    worst = recent.groupby("account_id")["days_past_due"].max()

    now = ledger[ledger["month_end"] == month].merge(extracts.accounts, on="account_id")
    model = extracts.model_parameters
    model = model[model["effective_from"] <= month]
    model = model[model["effective_from"] == model["effective_from"].max()]
    pds = model.set_index(["product", "grade"])["pd_12m"]
    lgds = model.drop_duplicates("product").set_index("product")["lgd"]
    pd_now = pds.loc[list(zip(now["product"], now["grade"], strict=True))].to_numpy()
    pd_then = pds.loc[list(zip(now["product"], now["origination_grade"], strict=True))].to_numpy()

    stage = np.ones(len(now), dtype=int)
    stage[(pd_now >= 2.5 * pd_then) & (pd_now - pd_then >= 0.01)] = 2
    stage[now["days_past_due"] >= 30] = 2
    stage[now["account_id"].map(worst).to_numpy() >= 90] = 3

    is_card = (now["product"] == "CRD").to_numpy()
    left = np.maximum(now["term_months"] - now["months_on_book"], 1) / 12
    life = np.where(is_card, PRODUCTS["CRD"]["life"], left)
    years = np.where(stage == 1, np.minimum(1, life), life)
    undrawn = np.maximum(now["credit_limit"] - now["balance"], 0) * now["product"].map(CCF)
    ead = now["balance"] + np.where(stage == 3, 0, undrawn)

    scenarios = extracts.scenarios
    scenarios = scenarios[scenarios["effective_from"] <= month]
    scenarios = scenarios[scenarios["effective_from"] == scenarios["effective_from"].max()]
    loss = np.zeros(len(now))
    for s in scenarios.itertuples():
        p = np.minimum(pd_now * s.pd_mult, 0.999999)
        chance = (1 - (1 - p) ** years) / (1 + now["interest_rate"].to_numpy()) ** (years / 2)
        severity = np.minimum(now["product"].map(lgds).to_numpy() * s.lgd_mult, 1)
        loss += s.weight * np.where(stage == 3, 1, chance) * severity * ead.to_numpy()
    uplift = np.zeros(len(now))
    for o in extracts.overlays.itertuples():
        if o.from_month <= month <= o.to_month:
            uplift[now["product"] == o.product] += o.uplift
    return pd.DataFrame(
        {"account_id": now["account_id"], "stage": stage, "total_ecl": loss * (1 + uplift)}
    )
