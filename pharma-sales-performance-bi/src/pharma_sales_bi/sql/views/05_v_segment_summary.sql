-- How the eligible pool, patient starts and field effort split across account segments (YTD).
CREATE OR REPLACE VIEW v_segment_summary AS
SELECT
    segment,
    COUNT(*) AS accounts,
    SUM(eligible_patients) AS eligible_patients,
    ROUND(SUM(eligible_patients) / SUM(SUM(eligible_patients)) OVER (), 4) AS share_of_eligible,
    SUM(new_starts_ytd) AS new_starts_ytd,
    ROUND(SUM(new_starts_ytd) / SUM(SUM(new_starts_ytd)) OVER (), 4) AS share_of_starts,
    SUM(calls_ytd) AS calls_ytd,
    ROUND(SUM(calls_ytd) / SUM(SUM(calls_ytd)) OVER (), 4) AS share_of_calls,
    ROUND(SUM(active_patients) / SUM(eligible_patients), 4) AS penetration,
    ROUND(SUM(units_ytd) / SUM(class_units_ytd), 4) AS market_share
FROM v_account_scorecard
GROUP BY segment
ORDER BY eligible_patients DESC;
