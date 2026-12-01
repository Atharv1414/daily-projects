-- Fixture list for a 16-club double round robin (30 rounds, 240 matches), built with the
-- circle method: club 16 stays fixed while the other 15 rotate one place each round.
-- Rounds 7, 14, 21 and 28 are midweek (Tuesday) rounds; about 2% of fixtures are postponed
-- and replayed later, which creates realistic variation in rest days.
with rounds as (
    select cast(range as integer) as r
    from range(15)
),

slots as (
    select cast(range as integer) as i
    from range(8)
),

circle as (
    select
        rounds.r as round_index,
        slots.i as slot_no,
        case when slots.i = 0 then 15 else (rounds.r + slots.i) % 15 end as team_a,
        case when slots.i = 0 then rounds.r else (rounds.r + 15 - slots.i) % 15 end as team_b
    from rounds
    cross join slots
),

first_half as (
    select
        round_index + 1 as round_no,
        slot_no,
        case when (round_index + slot_no) % 2 = 0 then team_a else team_b end + 1 as home_club_id,
        case when (round_index + slot_no) % 2 = 0 then team_b else team_a end + 1 as away_club_id
    from circle
),

all_rounds as (
    select
        round_no,
        slot_no,
        home_club_id,
        away_club_id
    from first_half
    union all
    select
        round_no + 15 as round_no,
        slot_no,
        away_club_id as home_club_id,
        home_club_id as away_club_id
    from first_half
),

dated as (
    select
        round_no,
        slot_no,
        home_club_id,
        away_club_id,
        round_no in (7, 14, 21, 28) as is_midweek,
        cast(round_no >= 7 as integer)
        + cast(round_no >= 14 as integer)
        + cast(round_no >= 21 as integer)
        + cast(round_no >= 28 as integer) as midweeks_so_far
    from all_rounds
),

scheduled as (
    select
        1000 + round_no * 10 + slot_no as match_id,
        round_no,
        home_club_id,
        away_club_id,
        is_midweek,
        cast(
            date '{{ var("season_start") }}'
            + to_days(cast(7 * (round_no - 1 - midweeks_so_far) as integer))
            + to_days(case when is_midweek then 3 else 0 end)
            as date
        ) as scheduled_date,
        case
            when is_midweek then '19:45'
            when {{ rand_int("round_no, slot_no, 'ko'", 8) }} = 0 then '12:30'
            when {{ rand_int("round_no, slot_no, 'ko'", 8) }} = 1 then '17:30'
            else '15:00'
        end as kickoff_time
    from dated
),

flagged as (
    select
        *,
        {{ rand_int("match_id, 'postpone'", 50) }} = 0 as was_postponed,
        max(scheduled_date) over () as final_round_date
    from scheduled
),

-- Postponed fixtures are rearranged for the Tuesdays after the final round, one per week, so a
-- club can never be asked to play twice in a few days.
rearranged as (
    select
        *,
        row_number() over (partition by was_postponed order by match_id) as postponed_seq
    from flagged
)

select
    rearranged.match_id,
    'Calder Vale League 2025-26' as competition,
    rearranged.round_no,
    rearranged.home_club_id,
    rearranged.away_club_id,
    rearranged.scheduled_date,
    case
        when rearranged.was_postponed
            then cast(
                rearranged.final_round_date
                + to_days(cast(7 * rearranged.postponed_seq - 4 as integer))
                as date
            )
        else rearranged.scheduled_date
    end as played_date,
    case when rearranged.was_postponed then '19:45' else rearranged.kickoff_time end
        as kickoff_time,
    rearranged.was_postponed,
    cast(
        clubs.capacity * (0.72 + 0.27 * {{ uniform("rearranged.match_id, 'crowd'") }}) as integer
    ) as attendance
from rearranged
inner join {{ ref('clubs') }} as clubs
    on rearranged.home_club_id = clubs.club_id
