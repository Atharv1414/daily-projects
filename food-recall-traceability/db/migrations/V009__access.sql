-- Who can do what. Nobody but the owner writes to tables directly: factory devices can only hand
-- in messages, and quality staff act through functions that keep the rules.

revoke execute on all functions in schema public from public;
revoke execute on all procedures in schema public from public;

grant usage on schema public to oak_ingest, oak_qa, oak_viewer;

grant execute on function submit_event(text, text, jsonb, timestamptz) to oak_ingest;

grant select on all tables in schema public to oak_viewer, oak_qa;
grant execute on function
trace_forward(text), trace_back(text), lot_id_of(text), recall_call_list(bigint, date),
fail(text, text, text)
to oak_viewer, oak_qa;

grant execute on function
open_recall(text [], text, text, text, boolean), release_lot(bigint, text, text, text),
close_recall(bigint, text), retry_quarantined(text, text)
to oak_qa;
grant insert on lot_extra_allergen to oak_qa;
