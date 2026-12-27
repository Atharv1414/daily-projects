-- Published loss factors. The high voltage factors from 1 October were published wrongly and put
-- right on 5 December, so runs before and after that day rightly use different numbers.
with bands (band, uplift) as (
    values ('night', -0.012), ('day', 0.0), ('peak', 0.021)
),

first_edition as (
    select
        classes.loss_class,
        bands.band,
        date '2025-04-01' as valid_from,
        date '2025-02-10' as published_on,
        round(classes.base_factor + bands.uplift, 3) as loss_factor
    from {{ ref('loss_classes') }} as classes
    cross join bands
)

select * from first_edition
union all
select
    first_edition.loss_class,
    first_edition.band,
    date '2025-10-01' as valid_from,
    editions.published_on,
    round(first_edition.loss_factor + editions.change, 3) as loss_factor
from first_edition
cross join (
    values (date '2025-08-20', 0.019), (date '2025-12-05', 0.004)
) as editions (published_on, change)
where first_edition.loss_class = 'HVB'
