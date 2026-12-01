-- The incremental fact must hold exactly the de-duplicated staging rows, at the same version.
select
    staged.event_id,
    staged.event_version as staged_version,
    loaded.event_version as loaded_version
from {{ ref('stg_match_events') }} as staged
full outer join {{ ref('fct_match_events') }} as loaded
    on staged.event_id = loaded.event_id
where
    staged.event_id is null
    or loaded.event_id is null
    or staged.event_version <> loaded.event_version
