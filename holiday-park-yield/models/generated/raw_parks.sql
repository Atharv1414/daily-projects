-- The four parks of Wrackwater Bay Holiday Parks, an invented UK operator.
-- Everything in the raw layer is generated in SQL so that `dbt build` alone creates the
-- warehouse: there is no download, no seed file and no Python step.
with listed as (
    select * from (
        values
        (1, 'Wrackwater Bay', 'Cornwall', 'South West', date '2026-03-13', date '2026-11-02', 1),
        (2, 'Hollin Edge', 'Derbyshire', 'Midlands', date '2026-02-13', date '2027-01-05', 0),
        (3, 'Saltmere Sands', 'Norfolk', 'East', date '2026-03-20', date '2026-10-31', 1),
        (4, 'Glencarron Shore', 'Argyll', 'Scotland', date '2026-04-03', date '2026-10-26', 1)
    ) as parks (
        park_id, park_name, county, region, season_opens_on, season_closes_on, is_coastal
    )
)

select
    park_id,
    park_name,
    county,
    region,
    season_opens_on,
    season_closes_on,
    is_coastal = 1 as is_coastal
from listed
