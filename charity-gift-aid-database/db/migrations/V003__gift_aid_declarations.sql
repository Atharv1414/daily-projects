-- Gift Aid declarations. A declaration covers a date range, usually "the past four years and all
-- future gifts". HMRC lets a supporter have several declarations over time, but two live ones that
-- overlap make an audit trail ambiguous, so the database forbids it with an exclusion constraint.

create table gift_aid_declaration (
    declaration_id bigint generated always as identity primary key,
    charity_id bigint not null,
    supporter_id bigint not null,
    made_on date not null,
    method text not null check (method in ('online', 'paper', 'oral')),
    covers daterange not null check (not isempty(covers) and lower_inf(covers) is false),
    -- Oral declarations only count once the charity has sent the supporter a written record.
    confirmation_sent_on date,
    cancelled_on date,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    foreign key (charity_id, supporter_id) references supporter (charity_id, supporter_id),
    -- Backdating is allowed for four years at most.
    check (lower(covers) >= made_on - interval '4 years'),
    check (method <> 'oral' or confirmation_sent_on is null or confirmation_sent_on >= made_on),
    check (cancelled_on is null or cancelled_on >= made_on),
    exclude using gist (supporter_id with =, covers with &&)
);

create trigger declaration_updated_at before update on gift_aid_declaration
for each row execute function touch_updated_at();

-- Makes a declaration with the usual wording: past four years and all future donations.
create function make_declaration(
    p_supporter_id bigint,
    p_made_on date,
    p_method text,
    p_backdate boolean default true
) returns bigint
language plpgsql
as $$
declare
    v_id bigint;
    v_charity bigint;
begin
    select charity_id into v_charity from supporter where supporter_id = p_supporter_id;
    if v_charity is null then
        raise exception 'supporter % not found', p_supporter_id using errcode = 'P0002';
    end if;

    insert into gift_aid_declaration (charity_id, supporter_id, made_on, method, covers, confirmation_sent_on)
    values (
        v_charity,
        p_supporter_id,
        p_made_on,
        p_method,
        daterange(
            case when p_backdate then (p_made_on - interval '4 years')::date else p_made_on end, null, '[)'
        ),
        case when p_method = 'oral' then null else p_made_on end
    )
    returning declaration_id into v_id;
    return v_id;
end;
$$;

-- Cancelling trims the range so it stops at the cancellation date. Gifts before it stay claimable.
create function cancel_declaration(p_declaration_id bigint, p_on date) returns void
language plpgsql
as $$
begin
    update gift_aid_declaration
    set cancelled_on = p_on,
        covers = daterange(lower(covers), greatest(p_on, lower(covers) + 1), '[)')
    where declaration_id = p_declaration_id and cancelled_on is null;
    if not found then
        raise exception 'declaration % is not live', p_declaration_id using errcode = 'P0002';
    end if;
end;
$$;

-- Whether a gift on a date is covered by a valid declaration.
create function gift_aid_covered(p_supporter_id bigint, p_on date) returns boolean
language sql
stable
as $$
    select exists (
        select 1
        from gift_aid_declaration as d
        where d.supporter_id = p_supporter_id
            and d.covers @> p_on
            and (d.method <> 'oral' or d.confirmation_sent_on is not null)
    )
$$;
