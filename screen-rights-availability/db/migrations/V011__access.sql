-- Two roles. Operations sees everything. Sales sees all availability, but only its own team's
-- deals: who bought what, and for how much, stays inside the team.
do $$
begin
    if not exists (select from pg_roles where rolname = 'rights_ops') then
        create role rights_ops nologin;
    end if;
    if not exists (select from pg_roles where rolname = 'rights_sales') then
        create role rights_sales nologin;
    end if;
end;
$$;

create table sales_member (
    login_name text primary key,
    sales_team text not null check (sales_team in ('UK', 'EUROPE', 'AMERICAS', 'REST'))
);

-- Security definer, so that members can't list each other. It reads session_user, the login itself:
-- `set role` can't change that, and neither can the caller.
create function my_sales_team() returns text
language sql
stable
security definer
set search_path = public, pg_temp
as $$
    select sales_team from sales_member
    where login_name = session_user;
$$;

grant select on work, work_leaf, territory, territory_leaf, media, media_leaf, rights_cell,
licensee to rights_sales, rights_ops;
grant select on all tables in schema public to rights_ops;
grant select on deal, deal_line, holdback, deal_event to rights_sales;

alter table deal enable row level security;
alter table deal_line enable row level security;
alter table holdback enable row level security;
alter table deal_event enable row level security;

create policy ops_sees_deals on deal for select to rights_ops using (true);
create policy ops_sees_lines on deal_line for select to rights_ops using (true);
create policy ops_sees_holdbacks on holdback for select to rights_ops using (true);
create policy ops_sees_events on deal_event for select to rights_ops using (true);

create policy team_sees_deals on deal for select to rights_sales
using (sales_team = (select my_sales_team()));
create policy team_sees_lines on deal_line for select to rights_sales
using (exists (
    select 1 from deal as d
    where d.deal_id = deal_line.deal_id
));
create policy team_sees_holdbacks on holdback for select to rights_sales
using (exists (
    select 1 from deal_line as l
    where l.line_id = holdback.line_id
));
create policy team_sees_events on deal_event for select to rights_sales
using (exists (
    select 1 from deal as d
    where d.deal_id = deal_event.deal_id
));

-- Sales acts through these. They run as the owner, so they check the team themselves, and an
-- error says why a deal is blocked without saying who is in the way.
create function sales_offer(p_licensee_id integer, p_lines jsonb, p_hold_days integer default 14)
returns integer
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
    v_deal_id integer;
begin
    if my_sales_team() is null then
        raise exception 'not a member of a sales team' using errcode = '42501';
    end if;
    v_deal_id := create_deal(p_licensee_id, my_sales_team(), p_lines);
    perform offer_deal(v_deal_id, p_hold_days);
    return v_deal_id;
end;
$$;

create function sales_withdraw(p_deal_id integer, p_note text) returns void
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
    if not exists (
        select from deal where deal_id = p_deal_id and sales_team = my_sales_team()
    ) then
        raise exception 'deal % not found', p_deal_id using errcode = 'P0002';
    end if;
    perform withdraw_deal(p_deal_id, p_note);
end;
$$;

revoke execute on all functions in schema public from public;
grant execute on function
territory_id_of(text), media_id_of(text), countries_in(integer, integer []), my_sales_team(),
find_available(text, text, daterange, boolean),
availability_of(integer, text, text, boolean, date),
next_window(integer, text, text, integer, boolean, date)
to rights_sales, rights_ops;
grant execute on function
sales_offer(integer, jsonb, integer), sales_withdraw(integer, text)
to rights_sales;
grant execute on all functions in schema public to rights_ops;
