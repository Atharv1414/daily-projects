-- Foundation: roles, shared types, error codes and reference data tables.
--
-- Oakbarrow Kitchens is a fictional UK maker of chilled ready meals. This database answers the
-- question every food maker is audited on: given any batch, where did it come from and where did
-- it go? All quantities are whole grams, so nothing is lost to rounding.

do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'oak_ingest') then
        create role oak_ingest nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'oak_qa') then
        create role oak_qa nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'oak_viewer') then
        create role oak_viewer nologin;
    end if;
end;
$$;

create type product_kind as enum ('raw', 'intermediate', 'finished');

create type event_type as enum (
    'receive', 'transform', 'despatch', 'dispose', 'count', 'void', 'correct_input'
);

create type inbox_status as enum ('pending', 'waiting', 'applied', 'quarantined', 'cancelled');

create type move_kind as enum (
    'receive', 'produce', 'consume', 'despatch', 'dispose', 'adjust'
);

create type recall_status as enum ('open', 'closed');

-- The 14 allergens that UK law requires on labels.
create table allergen (
    allergen text primary key check (allergen = lower(allergen))
);

insert into allergen (allergen) values
('celery'), ('crustaceans'), ('egg'), ('fish'), ('gluten'), ('lupin'), ('milk'),
('molluscs'), ('mustard'), ('nuts'), ('peanut'), ('sesame'), ('soya'), ('sulphites');

create table site (
    site_id integer generated always as identity primary key,
    code text not null unique,
    name text not null
);

create table supplier (
    supplier_id integer generated always as identity primary key,
    code text not null unique,
    name text not null
);

create table customer (
    customer_id integer generated always as identity primary key,
    code text not null unique,
    name text not null,
    recall_contact text not null
);

create table product (
    product_id integer generated always as identity primary key,
    sku text not null unique,
    name text not null,
    kind product_kind not null,
    shelf_life_days integer not null check (shelf_life_days > 0),
    -- Share of input weight that normally comes out as product, and how far off is worth a look.
    expected_yield numeric(5, 4) check (expected_yield > 0 and expected_yield <= 1.2),
    yield_tolerance numeric(5, 4) not null default 0.05 check (yield_tolerance > 0),
    check ((kind = 'raw') = (expected_yield is null))
);

-- Allergens printed on the label (finished goods) or in the specification (everything else).
create table product_allergen (
    product_id integer not null references product,
    allergen text not null references allergen,
    primary key (product_id, allergen)
);

create table recipe_line (
    product_id integer not null references product,
    input_product_id integer not null references product,
    grams_per_kg integer not null check (grams_per_kg > 0),
    primary key (product_id, input_product_id),
    check (product_id <> input_product_id)
);

-- Error codes used by event processing. Class FT is not used by PostgreSQL itself.
--   FT00x  might be cured by an event that has not arrived yet: the event waits
--   FT1xx  the event itself is wrong: it is quarantined
create table error_code (
    code char(5) primary key,
    name text not null unique,
    retryable boolean not null
);

insert into error_code (code, name, retryable) values
('FT001', 'unknown_lot', true),
('FT002', 'insufficient_stock', true),
('FT003', 'unknown_event', true),
('FT100', 'malformed', false),
('FT101', 'unknown_reference', false),
('FT102', 'wrong_product_kind', false),
('FT103', 'lot_already_exists', false),
('FT104', 'future_timestamp', false),
('FT105', 'lot_in_use', false),
('FT106', 'would_create_cycle', false),
('FT107', 'cannot_correct', false),
('FT108', 'conflicting_resend', false),
('FT109', 'waited_too_long', false);

-- Raises one of the codes above. `p_wait_for` names what a retryable event needs: a lot code, or
-- 'source/reference' of another event.
create function fail(p_name text, p_message text, p_wait_for text default null) returns void
language plpgsql
as $$
declare
    v_code text;
begin
    select code into strict v_code from error_code where name = p_name;
    raise exception '%', p_message using errcode = v_code, detail = coalesce(p_wait_for, '');
end;
$$;

-- Makes a table append-only: history is corrected by adding rows, never by editing them.
create function refuse_change() returns trigger
language plpgsql
as $$
begin
    raise exception '% is append-only', tg_table_name using errcode = '55000';
end;
$$;
