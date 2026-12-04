from pathlib import Path

import duckdb

PROCESSED = "data/processed/*.parquet"
OUTPUT = Path("output/punctuality.csv")
THRESHOLD_SECONDS = 180
AZURE_SOURCE = "az://processed/*.parquet"
AZURE_OUTPUT = "az://results/punctuality.csv"


def _query(source: str, output: str | Path, threshold_seconds: int) -> str:
    return f"""
COPY (
    WITH arrivals AS (
        SELECT
            BETRIEBSTAG,
            date_diff('second', strptime(ANKUNFTSZEIT, '%d.%m.%Y %H:%M'), AN_PROGNOSE) AS delay_seconds
        FROM '{source}'
        WHERE upper(PRODUKT_ID) = 'ZUG'
          AND AN_PROGNOSE_STATUS = 'REAL'
          AND ANKUNFTSZEIT IS NOT NULL
          AND NOT FAELLT_AUS_TF
    )
    SELECT
        BETRIEBSTAG,
        count(*) AS total,
        count(*) FILTER (WHERE delay_seconds <= {threshold_seconds}) AS on_time,
        count(*) FILTER (WHERE delay_seconds <= {threshold_seconds}) * 100.0 / count(*) AS percentage
    FROM arrivals
    GROUP BY BETRIEBSTAG
    ORDER BY BETRIEBSTAG
) TO '{output}' (HEADER, DELIMITER ',')
"""


def punctuality(
        source: str = PROCESSED, 
        output: Path = OUTPUT, 
        threshold_seconds: int = THRESHOLD_SECONDS,
) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True) 
    duckdb.sql(_query(source, output, threshold_seconds))
    return output  


def punctuality_azure() -> str:
    # managed identity only: runs inside the Azure job, not in local
    duckdb.sql("SET azure_transport_option_type = 'curl'")  # default transport can't find CA certs on Debian
    duckdb.sql(
        "CREATE SECRET (TYPE azure, PROVIDER credential_chain, "
        "CHAIN 'managed_identity', ACCOUNT_NAME 'swissrailyunus')"
    )
    duckdb.sql(_query(AZURE_SOURCE, AZURE_OUTPUT, THRESHOLD_SECONDS))
    return AZURE_OUTPUT

if __name__ == "__main__":
    print(punctuality())