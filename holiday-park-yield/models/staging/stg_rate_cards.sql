select
    rate_card_version,
    park_id,
    unit_grade,
    season_band,
    valid_from,
    valid_to,
    nightly_rate_pence,
    {{ pence_to_pounds('nightly_rate_pence') }} as nightly_rate_gbp
from {{ ref('raw_rate_cards') }}
