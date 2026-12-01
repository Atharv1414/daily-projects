-- Team sheets: eleven starters per side (with occasional rotation) and three substitutions.
-- Each of the eleven "slots" is occupied by exactly one player at any minute, which is what the
-- event feed uses to attribute on-ball actions to players.
with fixtures as (
    select
        match_id,
        home_club_id,
        away_club_id
    from {{ ref('raw_fixtures') }}
),

sides as (
    select
        match_id,
        home_club_id as club_id
    from fixtures
    union all
    select
        match_id,
        away_club_id as club_id
    from fixtures
),

slot_plan as (
    select
        sides.match_id,
        sides.club_id,
        cast(slot_numbers.range as integer) + 1 as slot_no
    from sides
    cross join range(11) as slot_numbers
),

starters as (
    select
        match_id,
        club_id,
        slot_no,
        case
            when slot_no > 1 and {{ uniform("match_id, club_id, slot_no, 'rest'") }} < 0.08
                then slot_no + 11
            else slot_no
        end as squad_no
    from slot_plan
),

-- Three changes per side, either the front three or the midfield three.
subs as (
    select
        starters.match_id,
        starters.club_id,
        starters.slot_no,
        starters.squad_no as starter_squad_no,
        case
            when starters.squad_no > 11 then starters.slot_no
            else starters.slot_no + 11
        end as sub_squad_no,
        58 + {{ rand_int("starters.match_id, starters.club_id, starters.slot_no, 'subtime'", 28) }}
            as sub_minute
    from starters
    where
        (
            {{ uniform("starters.match_id, starters.club_id, 'unit'") }} < 0.6
            and starters.slot_no between 9 and 11
        )
        or (
            {{ uniform("starters.match_id, starters.club_id, 'unit'") }} >= 0.6
            and starters.slot_no between 6 and 8
        )
)

select
    starters.match_id,
    starters.club_id,
    starters.club_id * 100 + starters.squad_no as player_id,
    starters.slot_no,
    true as is_starter,
    0 as minute_on,
    subs.sub_minute as minute_off
from starters
left join subs
    on
        starters.match_id = subs.match_id
        and starters.club_id = subs.club_id
        and starters.slot_no = subs.slot_no
union all
select
    match_id,
    club_id,
    club_id * 100 + sub_squad_no as player_id,
    slot_no,
    false as is_starter,
    sub_minute as minute_on,
    null as minute_off
from subs
