-- With 0 < share developed <= 1, the BF ultimate is the reported amount plus a non-negative
-- share of the prior, so it can never fall below what is already reported.
select *
from {{ ref('fct_bornhuetter_ferguson') }}
where
    share_developed between 0 and 1
    and bf_ultimate_gbp < latest_gbp - 0.01
