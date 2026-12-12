select
    BETRIEBSTAG as service_date,
    PRODUKT_ID as product,
    AN_PROGNOSE_STATUS as arrival_status,
    strptime(ANKUNFTSZEIT, '%d.%m.%Y %H:%M') as scheduled_arrival,
    AN_PROGNOSE as actual_arrival,
    FAELLT_AUS_TF as is_cancelled
from {{ source('raw', 'arrivals') }} 

