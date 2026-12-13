-- Reserving classes. The prior expected loss ratios feed Bornhuetter-Ferguson; they are the
-- pricing team's plan figures, deliberately not the simulator's true values, as in real life.
select
    v.line_code,
    v.line_name,
    v.tail_type,
    v.prior_loss_ratio,
    v.description
from (
    values
    (
        'motor_own_damage', 'Motor own damage', 'short', 0.72,
        'Repairs and write-offs of the policyholder''s own vehicle; salvage recoveries.'
    ),
    (
        'motor_bodily_injury', 'Motor bodily injury', 'long', 0.70,
        'Third-party injury claims; slow to report, slow to settle, under-reserved early.'
    ),
    (
        'home_buildings', 'Home buildings', 'medium', 0.64,
        'Escape of water, subsidence and storm damage to the structure.'
    ),
    (
        'home_contents', 'Home contents', 'short', 0.60,
        'Theft, accidental damage and loss of possessions.'
    )
) as v (line_code, line_name, tail_type, prior_loss_ratio, description)
