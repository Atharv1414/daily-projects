import pandas as pd

from leisure_membership_pricing.cleaning import clean_spells, normalise_centre, normalise_tier


def raw(**overrides):
    row = dict(
        spell_id="SP1",
        member_id="100001",
        centre="Hollinsby",
        tier="Standard",
        start_date="01/02/2024",
        end_date="",
        end_reason="",
    )
    row.update(overrides)
    return row


def test_centre_and_tier_variants_are_normalised():
    assert normalise_centre("  hollinsby ") == "Hollinsby"
    assert normalise_centre("Stanbury X") == "Stanbury Cross"
    assert normalise_centre("Pennick  Vale") == "Pennick Vale"
    assert normalise_centre("Nowhere") is None
    assert normalise_tier("OFF-PEAK") == "off_peak"
    assert normalise_tier("Conc.") == "concession"
    assert normalise_tier("") is None


def test_each_rule_removes_and_counts_its_rows():
    df = pd.DataFrame(
        [
            raw(),
            raw(),  # exact duplicate
            raw(spell_id="SP2", member_id="TEST001"),
            raw(spell_id="SP3", member_id="100003", tier=""),
            raw(
                spell_id="SP4",
                member_id="100004",
                start_date="10/05/2024",
                end_date="31/03/2024",
                end_reason="Left",
            ),
            raw(
                spell_id="SP5",
                member_id="100005",
                centre="MARROWFIELD",
                tier="offpeak",
                end_date="31/07/2024",
                end_reason="Left",
            ),
        ]
    )
    clean, log = clean_spells(df)
    steps = dict(log.steps)
    assert steps["dropped exact duplicate rows"] == 1
    assert steps["dropped staff test accounts"] == 1
    assert steps["dropped missing tier"] == 1
    assert steps["dropped end date before start date"] == 1
    assert steps["fixed centre spelling"] == 1
    assert steps["fixed tier spelling"] == 1
    assert list(clean["member_id"]) == [100001, 100005]
    assert log.rows_out == len(clean)
    fixed = clean.iloc[1]
    assert (fixed["centre"], fixed["tier"], fixed["status"]) == ("Marrowfield", "off_peak", "left")


def test_unreadable_dates_are_dropped_and_counted_not_treated_as_active():
    df = pd.DataFrame(
        [
            raw(),
            raw(spell_id="SP2", end_date="31/02/2024", end_reason="Left"),
            raw(spell_id="SP3", start_date="?"),
        ]
    )
    clean, log = clean_spells(df)
    assert dict(log.steps)["dropped unreadable date"] == 2
    assert dict(log.steps)["dropped end date before start date"] == 0
    assert list(clean["spell_id"]) == ["SP1"] and log.rows_out == 1


def test_status_follows_end_reason_and_dates(results):
    s = results.spells
    assert set(s["status"]) == {"active", "left", "switched"}
    assert s.loc[s["status"] == "active", "end"].isna().all()
    assert s.loc[s["status"] != "active", "end"].notna().all()
    assert (s["end"].isna() | (s["end"] >= s["start"])).all()


def test_full_export_log_adds_up(results):
    log = results.log
    assert log.rows_out == len(results.spells)
    assert dict(log.steps)["dropped staff test accounts"] == 5
    assert not results.spells["member_id"].astype(str).str.startswith("TEST").any()
    assert not results.spells.duplicated(["spell_id"]).any()
