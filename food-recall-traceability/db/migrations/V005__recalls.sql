-- Recalls: freeze everything made from a suspect lot and say who has it.

create table recall_case (
    case_id bigint generated always as identity primary key,
    title text not null,
    reason text not null,
    status recall_status not null default 'open',
    is_drill boolean not null default false,
    opened_by text not null,
    opened_at timestamptz not null default now(),
    closed_at timestamptz,
    closing_note text,
    check ((status = 'closed') = (closed_at is not null and closing_note is not null))
);

create table recall_root (
    case_id bigint not null references recall_case,
    lot_id bigint not null references lot,
    primary key (case_id, lot_id)
);

-- `linked` goes false when a correction shows the lot never contained the suspect one. The lot
-- stays on hold until a person releases it: software may add to a recall, never shrink it.
create table recall_lot (
    case_id bigint not null references recall_case,
    lot_id bigint not null references lot,
    added_at timestamptz not null default clock_timestamp(),
    linked boolean not null default true,
    released_at timestamptz,
    released_by text,
    release_note text,
    primary key (case_id, lot_id),
    check ((released_at is null) = (released_by is null)),
    check ((released_at is null) = (release_note is null))
);

create index recall_lot_held_idx on recall_lot (lot_id) where released_at is null;

create function is_held(p_lot_id bigint) returns boolean
language sql
stable
as $$
    select exists (select 1 from recall_lot where lot_id = p_lot_id and released_at is null);
$$;

-- Brings one case in line with the current family tree.
create function refresh_recall(p_case bigint) returns integer
language plpgsql
as $$
declare
    v_added integer;
begin
    with affected as (
        select r.lot_id from recall_root as r where r.case_id = p_case
        union
        select c.descendant_id
        from recall_root as r
        join lot_closure as c on c.ancestor_id = r.lot_id
        where r.case_id = p_case
    )

    insert into recall_lot (case_id, lot_id)
    select p_case, a.lot_id from affected as a
    on conflict (case_id, lot_id) do nothing;
    get diagnostics v_added = row_count;

    update recall_lot as rl set linked = n.linked
    from (
        select x.lot_id, exists (
            select 1 from recall_root as r
            where r.case_id = p_case and (
                r.lot_id = x.lot_id or exists (
                    select 1 from lot_closure as c
                    where c.ancestor_id = r.lot_id and c.descendant_id = x.lot_id
                )
            )
        ) as linked
        from recall_lot as x
        where x.case_id = p_case
    ) as n
    where rl.case_id = p_case and rl.lot_id = n.lot_id and rl.linked <> n.linked;
    return v_added;
end;
$$;

-- Called whenever the tree changes under `p_lot_ids`. Late events are normal, so a recall opened
-- at nine can gain lots at ten when a scanner comes back into range.
create function refresh_open_recalls(p_lot_ids bigint []) returns void
language plpgsql
as $$
declare
    v_case bigint;
begin
    for v_case in
        select distinct rl.case_id
        from recall_lot as rl
        join recall_case as rc on rc.case_id = rl.case_id and rc.status = 'open'
        where rl.lot_id = any(p_lot_ids)
        order by rl.case_id
    loop
        perform refresh_recall(v_case);
    end loop;
end;
$$;

create function open_recall(
    p_lots text [], p_title text, p_reason text, p_opened_by text, p_is_drill boolean default false
) returns bigint
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
    v_case bigint;
begin
    if coalesce(cardinality(p_lots), 0) = 0 then
        perform fail('malformed', 'a recall needs at least one lot');
    end if;
    -- No event may slip between working out the scope and placing the holds.
    perform lock_genealogy(true);
    insert into recall_case (title, reason, opened_by, is_drill)
    values (p_title, p_reason, p_opened_by, p_is_drill)
    returning case_id into v_case;
    insert into recall_root (case_id, lot_id)
    select distinct v_case, lot_id_of(x.code) from unnest(p_lots) as x (code);
    perform refresh_recall(v_case);
    return v_case;
end;
$$;

create function release_lot(p_case bigint, p_lot text, p_by text, p_note text) returns void
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
    if coalesce(trim(p_note), '') = '' then
        perform fail('malformed', 'say why the lot is safe to release');
    end if;
    update recall_lot set released_at = clock_timestamp(), released_by = p_by, release_note = p_note
    where case_id = p_case and lot_id = lot_id_of(p_lot) and released_at is null;
    if not found then
        perform fail('cannot_correct', format('lot %s is not on hold for this recall', p_lot));
    end if;
end;
$$;

create function close_recall(p_case bigint, p_note text) returns void
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
    v_left bigint;
begin
    select coalesce(sum(l.on_hand_g), 0) into v_left
    from recall_lot as rl
    join lot as l on l.lot_id = rl.lot_id
    where rl.case_id = p_case and rl.released_at is null;
    if v_left > 0 then
        perform fail(
            'cannot_correct',
            format('%s g is still in stock: dispose of it or release it first', v_left)
        );
    end if;
    update recall_case set status = 'closed', closed_at = clock_timestamp(), closing_note = p_note
    where case_id = p_case and status = 'open';
    if not found then
        perform fail('cannot_correct', 'there is no open recall with that number');
    end if;
end;
$$;
