-- Sanity checks on the xG model: closer shots, open-play shots without pressure and shots with
-- the feet must be worth more than otherwise identical alternatives.
with cases as (
    select
        {{ xg('90.0', '50.0', 'false', 'false', 'false') }} as close_foot,
        {{ xg('75.0', '50.0', 'false', 'false', 'false') }} as far_foot,
        {{ xg('90.0', '50.0', 'true', 'false', 'false') }} as close_header,
        {{ xg('90.0', '50.0', 'false', 'true', 'false') }} as close_pressured,
        {{ xg('90.0', '80.0', 'false', 'false', 'false') }} as close_wide
)

select *
from cases
where
    not (close_foot > far_foot)
    or not (close_foot > close_header)
    or not (close_foot > close_pressured)
    or not (close_foot > close_wide)
