-- Minimal assertion helpers (loaded before every test file by scripts/test.sh).
create or replace function pg_temp.assert_eq(actual anyelement, expected anyelement, label text)
returns void
language plpgsql
as $$
begin
    if actual is distinct from expected then
        raise exception 'FAIL %: expected %, got %', label, expected, actual;
    end if;
    raise notice 'ok - %', label;
end;
$$;

create or replace function pg_temp.assert_raises(sql text, expected_sqlstate text, label text)
returns void
language plpgsql
as $$
begin
    execute sql;
    raise exception 'FAIL %: expected SQLSTATE %, but no error was raised', label, expected_sqlstate;
exception
    when others then
        if sqlstate = expected_sqlstate then
            raise notice 'ok - %', label;
        elsif sqlerrm like 'FAIL %' then
            raise;
        else
            raise exception 'FAIL %: expected SQLSTATE %, got % (%)',
                label, expected_sqlstate, sqlstate, sqlerrm;
        end if;
end;
$$;
