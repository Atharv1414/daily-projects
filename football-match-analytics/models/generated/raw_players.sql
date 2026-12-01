-- Squad register: 22 players per club. Squad numbers 1-11 are the usual starters and 12-22 the
-- reserves for the same positions (12 = reserve keeper, 13-16 defenders, and so on).
with squad as (
    select
        clubs.club_id,
        cast(numbers.range as integer) + 1 as squad_no
    from {{ ref('clubs') }} as clubs
    cross join range(22) as numbers
),

names as (
    select
        [
            'Aaron', 'Ben', 'Callum', 'Daniel', 'Ellis', 'Finley', 'George', 'Harvey', 'Isaac',
            'Jack', 'Kieran', 'Liam', 'Mason', 'Nathan', 'Owen', 'Patrick', 'Reece', 'Sam',
            'Tom', 'Tyler', 'Will', 'Zach', 'Rhys', 'Jamal', 'Kofi', 'Luca', 'Mateo', 'Oisin',
            'Hamza', 'Ravi'
        ] as first_names,
        [
            'Atherton', 'Bramley', 'Carver', 'Dixon', 'Ellwood', 'Fairclough', 'Garside',
            'Hargreaves', 'Ibbotson', 'Jowett', 'Kershaw', 'Lockwood', 'Marsden', 'Nuttall',
            'Oldroyd', 'Pickles', 'Quarmby', 'Ramsden', 'Sutcliffe', 'Thewlis', 'Uttley',
            'Varley', 'Whiteley', 'Yeadon', 'Asante', 'Okafor', 'Mensah', 'Begum', 'Kowalski',
            'Novak', 'Haddad', 'Ferreira', 'Doherty', 'MacLeod', 'Pryce', 'Rossi', 'Singh',
            'Walsh', 'Ahmed', 'Brennan'
        ] as last_names
)

select
    squad.club_id * 100 + squad.squad_no as player_id,
    squad.club_id,
    squad.squad_no,
    names.first_names[1 + {{ rand_int("squad.club_id, squad.squad_no, 'first'", 30) }}]
    || ' '
    || names.last_names[1 + {{ rand_int("squad.club_id, squad.squad_no, 'last'", 40) }}]
        as player_name,
    case
        when squad.squad_no in (1, 12) then 'GK'
        when squad.squad_no between 2 and 5 or squad.squad_no between 13 and 16 then 'DF'
        when squad.squad_no between 6 and 8 or squad.squad_no between 17 and 19 then 'MF'
        else 'FW'
    end as position_code,
    cast(
        date '1990-01-01' + to_days({{ rand_int("squad.club_id, squad.squad_no, 'dob'", 5200) }})
        as date
    ) as date_of_birth
from squad
cross join names
