-- The published rate card: a nightly price per park, unit grade and season band.
--
-- Two versions are in force over the period, because the group repriced in October 2025 for the
-- 2026 season. Which version applies to a booking depends on *when it was taken*, not on when
-- the guest stays, so every price comparison downstream is an as-at-booking-time join.
with bands as (
    select * from (
        values
        ('PEAK', 100), ('HIGH', 78), ('MID', 58), ('LOW', 42)
    ) as b (season_band, index_points)
),

base_rates as (
    select * from (
        values
        (1, 'LODGE', 21500), (1, 'CARAVAN', 12400), (1, 'POD', 7900), (1, 'TOURING', 4600),
        (2, 'LODGE', 18900), (2, 'CARAVAN', 9800), (2, 'POD', 6900), (2, 'TOURING', 3900),
        (3, 'LODGE', 19800), (3, 'CARAVAN', 11600), (3, 'POD', 7200), (3, 'TOURING', 4200),
        (4, 'LODGE', 20400), (4, 'CARAVAN', 10200), (4, 'POD', 7600), (4, 'TOURING', 3600)
    ) as r (park_id, unit_grade, peak_rate_pence)
),

card_versions as (
    select * from (
        values
        (1, date '2023-10-01', date '2025-09-30', 1.000),
        (2, date '2025-10-01', date '2099-12-31', 1.062)
    ) as v (rate_card_version, valid_from, valid_to, uplift)
)

select
    card_versions.rate_card_version,
    base_rates.park_id,
    base_rates.unit_grade,
    bands.season_band,
    card_versions.valid_from,
    card_versions.valid_to,
    cast(
        round(
            base_rates.peak_rate_pence * bands.index_points / 100.0
            * card_versions.uplift / 50.0
        ) * 50 as integer
    ) as nightly_rate_pence
from base_rates
cross join bands
cross join card_versions
