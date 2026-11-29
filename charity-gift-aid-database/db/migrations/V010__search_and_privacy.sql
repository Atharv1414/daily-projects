-- Supporter search, consent-aware contact lists and UK GDPR erasure.

-- Free-text search over name, postcode and email, ranked. websearch_to_tsquery accepts what people
-- type ("jones -smith", "sw1a 1aa") without throwing on stray punctuation.
create function search_supporters(p_query text, p_limit integer default 20)
returns table (supporter_id bigint, display_name text, postcode text, rank real)
language sql
stable
as $$
    select
        s.supporter_id,
        concat_ws(' ', s.title, s.first_name, s.last_name),
        s.postcode,
        ts_rank(s.search, q.query)
    from supporter as s
    cross join websearch_to_tsquery('simple', p_query) as q (query)
    where s.search @@ q.query and s.erased_at is null
    order by ts_rank(s.search, q.query) desc, s.supporter_id
    limit least(p_limit, 200)
$$;

-- People who may be contacted on a channel: consent granted, not withdrawn, alive, not erased.
-- The @> containment test is answered from the jsonb_path_ops GIN index.
create function contactable_supporters(p_channel text)
returns table (supporter_id bigint, email text, consent_at date)
language sql
stable
as $$
    select
        s.supporter_id,
        s.email,
        (s.consent -> p_channel ->> 'at')::date
    from supporter as s
    where
        s.consent @> jsonb_build_object(p_channel, jsonb_build_object('granted', true))
        and not s.is_deceased
        and s.erased_at is null
    order by s.supporter_id
$$;

-- Erasure under UK GDPR, balanced against HMRC's rule that Gift Aid records are kept for six
-- years: personal details go, the financial facts stay, linked to an anonymous supporter id.
-- A supporter with Gift Aid claimed in the last six years keeps the claim-line copy HMRC needs.
create function erase_supporter(p_supporter_id bigint) returns text
language plpgsql
as $$
declare
    v_kept boolean;
begin
    perform 1 from supporter where supporter_id = p_supporter_id and erased_at is null for update;
    if not found then
        raise exception 'supporter % not found or already erased', p_supporter_id using errcode = 'P0002';
    end if;

    update supporter
    set title = null,
        first_name = null,
        last_name = null,
        house = null,
        postcode = null,
        email = null,
        consent = '{}',
        erased_at = now()
    where supporter_id = p_supporter_id;

    update mandate set status = 'cancelled', cancelled_on = current_date
    where supporter_id = p_supporter_id and status <> 'cancelled';

    select exists (
        select 1
        from gift_aid_claim_line as l
        inner join gift_aid_claim as c on l.claim_id = c.claim_id
        where l.supporter_id = p_supporter_id and c.period_end > current_date - interval '6 years'
    ) into v_kept;

    return case
        when v_kept then 'erased; Gift Aid claim lines retained for HMRC (six years)'
        else 'erased'
    end;
end;
$$;

grant execute on function search_supporters(text, integer), contactable_supporters(text)
to giving_fundraiser;
grant execute on function erase_supporter(bigint) to giving_finance;

revoke execute on function search_supporters(text, integer), contactable_supporters(text),
erase_supporter(bigint) from public;
