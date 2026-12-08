-- The network row of the scorecard and the sum of base rows must equal fct_flights.
with fact as (
    select
        count(*) as flights,
        count(*) filter (where is_cancelled) as cancelled,
        count(*) filter (where is_on_time_arrival) as on_time
    from {{ ref('fct_flights') }}
),

network as (
    select
        flights_scheduled,
        flights_cancelled
    from {{ ref('mart_otp_scorecard') }}
    where grain = 'network'
),

bases as (
    select
        sum(flights_scheduled) as flights,
        sum(flights_cancelled) as cancelled
    from {{ ref('mart_otp_scorecard') }}
    where grain = 'base'
)

select
    fact.flights,
    fact.cancelled,
    network.flights_scheduled,
    bases.flights as base_flights
from fact
cross join network
cross join bases
where
    fact.flights <> network.flights_scheduled
    or fact.cancelled <> network.flights_cancelled
    or fact.flights <> bases.flights
    or fact.cancelled <> bases.cancelled
