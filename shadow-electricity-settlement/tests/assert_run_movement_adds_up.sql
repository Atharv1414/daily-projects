select *
from {{ ref('mart_run_movement') }}
where
    abs(
        from_gbp + estimates_replaced_gbp + reads_corrected_gbp + loss_factors_gbp
        + regional_correction_gbp - to_gbp
    ) > 0.01
