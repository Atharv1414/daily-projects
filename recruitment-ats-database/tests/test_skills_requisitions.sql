-- Skills taxonomy and requisition rules.

select pg_temp.assert_eq(
    (
        select array_agg(s.name order by s.name)
        from skill_closure as c
        inner join skill as s on c.descendant_id = s.skill_id
        where c.ancestor_id = pg_temp.fx('sk_languages')
    ),
    array['FX Go', 'FX Languages', 'FX Rust'],
    'the closure of a skill is itself plus everything beneath it'
);

select pg_temp.assert_eq(
    (
        select depth from skill_closure
        where ancestor_id = pg_temp.fx('sk_engineering') and descendant_id = pg_temp.fx('sk_rust')
    ),
    2,
    'closure depth counts levels'
);

select pg_temp.assert_raises(
    format(
        'update skill set parent_id = %s where skill_id = %s',
        pg_temp.fx('sk_rust'),
        pg_temp.fx('sk_engineering')
    ),
    '23514',
    'a skill cannot be moved beneath its own descendant'
);

select pg_temp.assert_raises(
    format('update skill set parent_id = skill_id where skill_id = %s', pg_temp.fx('sk_go')),
    '23514',
    'a skill cannot be its own parent'
);

select pg_temp.assert_raises(
    format(
        $$insert into requisition
            (client_id, hiring_manager_id, owner_id, title, salary_min, salary_max)
          values (%s, %s, %s, 'Too wide', 30000, 70000)$$,
        pg_temp.fx('client'), pg_temp.fx('hana'), pg_temp.fx('rae')
    ),
    '23514',
    'a salary band wider than double its floor is refused'
);

select pg_temp.assert_raises(
    format(
        $$insert into requisition
            (client_id, hiring_manager_id, owner_id, title, salary_min, salary_max)
          values ((select min(client_id) from client), %s, %s, 'Wrong manager', 30000, 35000)$$,
        pg_temp.fx('hana'), pg_temp.fx('rae')
    ),
    '23514',
    'the hiring manager must work for the requisition''s client'
);

select pg_temp.assert_raises(
    format(
        $$insert into requisition
            (client_id, hiring_manager_id, owner_id, title, salary_min, salary_max)
          values (%s, %s, %s, 'Manager as owner', 30000, 35000)$$,
        pg_temp.fx('client'), pg_temp.fx('hana'), pg_temp.fx('hana')
    ),
    '23514',
    'only recruiters can own a requisition'
);

select pg_temp.assert_raises(
    format(
        $$update requisition
          set screening_rules = '[{"question": "x", "op": "gte", "value": "three"}]'
          where requisition_id = %s$$,
        pg_temp.fx('req')
    ),
    '22023',
    'a numeric screening rule with a text value is refused'
);

select pg_temp.assert_eq(
    (
        select opened_at is not null from requisition
        where requisition_id = pg_temp.fx('req')
    ),
    true,
    'opening a requisition stamps opened_at'
);

select pg_temp.assert_eq(
    failed_screening_rules(
        '[{"question": "years", "op": "gte", "value": 3},
          {"question": "licence", "op": "eq", "value": true}]',
        '{"years": 5, "licence": true}'
    ),
    '[]'::jsonb,
    'answers meeting every rule fail none'
);

select pg_temp.assert_eq(
    jsonb_array_length(failed_screening_rules(
        '[{"question": "years", "op": "gte", "value": 3},
          {"question": "licence", "op": "eq", "value": true}]',
        '{"years": "lots"}'
    )),
    2,
    'non-numeric and missing answers fail their rules instead of erroring'
);
