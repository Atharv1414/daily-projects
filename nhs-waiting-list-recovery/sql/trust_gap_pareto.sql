-- Trusts ranked by how many more patients must be under 18 weeks to hit their March 2027 target, with the running share of the total gap.
SELECT provider, name, icb, type, waiting, pct_18_baseline, pct_18, target, gap_pathways, status,
       ROW_NUMBER() OVER (ORDER BY gap_pathways DESC, provider) AS gap_rank,
       SUM(gap_pathways) OVER (ORDER BY gap_pathways DESC, provider ROWS UNBOUNDED PRECEDING)
         / SUM(gap_pathways) OVER () AS cumulative_share
FROM targets
WHERE gap_pathways > 0
QUALIFY cumulative_share <= 1
ORDER BY gap_rank
