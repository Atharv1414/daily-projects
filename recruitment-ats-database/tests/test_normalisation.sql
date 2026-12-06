-- Email and phone normalisation, generated columns and working-day arithmetic.

select pg_temp.assert_eq(
    normalise_email('Ada.Quill+jobs@Gmail.com'), 'adaquill@gmail.com',
    'gmail dots and +tags are removed and case is folded'
);
select pg_temp.assert_eq(
    normalise_email('ada.quill@googlemail.com'), 'adaquill@gmail.com',
    'googlemail.com is the same mailbox as gmail.com'
);
select pg_temp.assert_eq(
    normalise_email(' J.Smith+cv@Outlook.com '), 'j.smith@outlook.com',
    'other providers keep dots but lose +tags and whitespace'
);

select pg_temp.assert_eq(
    (
        select count(distinct normalise_uk_phone(p))::integer
        from unnest(array[
            '07700 900123', '+44 7700 900123', '(07700) 900-123', '0044 7700900123', '07700900123'
        ]) as p
    ),
    1,
    'five ways of writing one UK mobile normalise to a single E.164 number'
);
select pg_temp.assert_eq(
    normalise_uk_phone('07700 900123'), '+447700900123', 'national format becomes E.164'
);
select pg_temp.assert_eq(
    normalise_uk_phone('+1 (212) 555-0100'), '12125550100', 'non-UK numbers are kept as digits'
);

select pg_temp.assert_eq(
    (
        select email_norm from candidate
        where candidate_id = pg_temp.fx('ada')
    ),
    'adaquill@gmail.com',
    'email_norm is a stored generated column'
);

select pg_temp.assert_raises(
    $$insert into candidate (full_name, email) values ('Ada Again', 'adaquill@gmail.com')$$,
    '23505',
    'the same mailbox cannot be registered twice among live candidates'
);

select pg_temp.assert_raises(
    $$insert into candidate (full_name) values ('No Contact')$$,
    '23514',
    'a live candidate needs an email or a phone number'
);

select pg_temp.assert_eq(
    working_days_between('2026-12-24', '2026-12-29'), 1,
    'Christmas, the weekend and the substitute Boxing Day are not working days'
);
select pg_temp.assert_eq(
    working_days_between('2026-11-30', '2026-12-07'), 5, 'a plain week has five working days'
);

select pg_temp.assert_eq(
    (
        select search_doc @@ to_tsquery('english', 'payment') from candidate
        where candidate_id = pg_temp.fx('ada')
    ),
    true,
    'the generated search document stems CV text (payments -> payment)'
);
