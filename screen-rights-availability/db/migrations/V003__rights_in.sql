-- What the distributor has bought from producers, and the availability grid built from it.
create table licensor (
    licensor_id integer generated always as identity primary key,
    licensor_name text not null unique
);

create table acquisition (
    acquisition_id integer generated always as identity primary key,
    licensor_id integer not null references licensor (licensor_id),
    work_id integer not null references work (work_id),
    territory_id integer not null references territory (territory_id),
    excluded_territories integer [] not null default '{}',
    media_id integer not null references media (media_id),
    period daterange not null,
    advance_pence bigint not null default 0 check (advance_pence >= 0),
    commission_pct numeric(5, 2) not null default 25 check (commission_pct between 0 and 100),
    check (not isempty(period) and lower(period) is not null and lower_inc(period))
);
create index acquisition_work_idx on acquisition (work_id);

-- One row for each film or season, country and medium the distributor has any right to.
--   owned          when the distributor holds the right
--   shared_free    when a non-exclusive licence could still be sold
--   exclusive_free when an exclusive one could
-- All three are sets of date ranges, because rights lapse, get renewed and are sold in windows.
create table rights_cell (
    work_id integer not null references work (work_id),
    country_id integer not null references territory (territory_id),
    media_id integer not null references media (media_id),
    owned datemultirange not null check (not isempty(owned)),
    shared_free datemultirange not null,
    exclusive_free datemultirange not null,
    primary key (work_id, country_id, media_id),
    check (shared_free <@ owned and exclusive_free <@ shared_free)
);

-- Every change to one work's rights goes through this lock, so two deals for the same film can't
-- both read "available". NO KEY UPDATE leaves foreign-key checks on the work alone.
create function lock_works(p_work_ids integer []) returns void
language plpgsql
as $$
begin
    perform from work
    where work_id in (select l.work_id from work_leaf as l where l.ancestor_id = any (p_work_ids))
    order by work_id
    for no key update;
end;
$$;
