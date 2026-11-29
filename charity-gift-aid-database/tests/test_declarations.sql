-- Gift Aid declarations: date coverage, the no-overlap rule, backdating and cancellation.
select make_declaration(pg_temp.sid('Ada'), '2025-06-01', 'online');

select pg_temp.assert_eq(
    gift_aid_covered(pg_temp.sid('Ada'), '2021-06-01'),
    true,
    'backdated four years covers 2021-06-01'
);
select pg_temp.assert_eq(
    gift_aid_covered(pg_temp.sid('Ada'), '2021-05-31'), false, 'but not the day before'
);
select pg_temp.assert_eq(
    gift_aid_covered(pg_temp.sid('Ada'), '2030-01-01'), true, 'open-ended into the future'
);

select pg_temp.assert_raises(
    format('select make_declaration(%s, %L, %L)', pg_temp.sid('Ada'), '2025-07-01', 'paper'),
    '23P01', 'overlapping live declaration is refused by the exclusion constraint'
);

select pg_temp.assert_raises(
    format(
        'insert into gift_aid_declaration (charity_id, supporter_id, made_on, method, covers) '
        'values (%s, %s, %L, %L, daterange(%L, null))',
        pg_temp.cid(), pg_temp.sid('Brian'), '2025-01-01', 'paper', '2020-01-01'
    ),
    '23514', 'backdating more than four years breaks a check constraint'
);

select cancel_declaration(
    (
        select declaration_id from gift_aid_declaration
        where supporter_id = pg_temp.sid('Ada')
    ),
    '2025-09-30'
);
select pg_temp.assert_eq(
    gift_aid_covered(pg_temp.sid('Ada'), '2025-09-29'),
    true,
    'gifts before cancellation stay covered'
);
select pg_temp.assert_eq(
    gift_aid_covered(pg_temp.sid('Ada'), '2025-09-30'),
    false,
    'cancellation date itself is not covered'
);

-- After cancelling, a fresh declaration from the cancellation date onwards no longer overlaps.
select make_declaration(pg_temp.sid('Ada'), '2025-09-30', 'online', false);
select pg_temp.assert_eq(
    (
        select count(*) from gift_aid_declaration
        where supporter_id = pg_temp.sid('Ada')
    ), 2::bigint,
    'a new declaration can follow a cancelled one'
);

select make_declaration(pg_temp.sid('Brian'), '2025-03-01', 'oral');
select pg_temp.assert_eq(
    gift_aid_covered(pg_temp.sid('Brian'), '2025-04-01'), false,
    'an oral declaration does not count until confirmed in writing'
);
update gift_aid_declaration set confirmation_sent_on = '2025-03-03'
where supporter_id = pg_temp.sid('Brian');
select pg_temp.assert_eq(
    gift_aid_covered(pg_temp.sid('Brian'), '2025-04-01'), true, 'confirmed oral declaration counts'
);
