select *
from {{ ref('fct_daily_punctuality') }}
where on_time > total
   or percentage not between 0 and 100