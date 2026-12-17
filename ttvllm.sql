SELECT
    ORDER_DATE,
    REGION,
    CATEGORY,
    PRICE,
    QUANTITY,
    DISCOUNT
FROM RETAIL_AI_VIEW
LIMIT 10;

--revenue data for last 6 months
'''SELECT MAX(ORDER_DATE) AS LATEST_ORDER_DATE
FROM RETAIL_AI_VIEW;'''

SELECT
    DATE_TRUNC('MONTH', ORDER_DATE) AS MONTH,
    REGION,
    CATEGORY,
    SUM(PRICE * QUANTITY * (1 - DISCOUNT)) AS REVENUE
FROM RETAIL_AI_VIEW
WHERE ORDER_DATE >= DATEADD(
    MONTH,
    -6,
    (SELECT MAX(ORDER_DATE) FROM RETAIL_AI_VIEW)
)
GROUP BY
    DATE_TRUNC('MONTH', ORDER_DATE),
    REGION,
    CATEGORY
ORDER BY
    MONTH,
    REGION,
    CATEGORY;


-- feeding data into llm
WITH revenue_data AS (
    SELECT
        DATE_TRUNC('MONTH', ORDER_DATE) AS MONTH,
        REGION,
        CATEGORY,
        SUM(PRICE * QUANTITY * (1 - DISCOUNT)) AS REVENUE
    FROM RETAIL_AI_VIEW
    WHERE ORDER_DATE >= DATEADD(
        MONTH,
        -6,
        (SELECT MAX(ORDER_DATE) FROM RETAIL_AI_VIEW)
    )
    GROUP BY
        DATE_TRUNC('MONTH', ORDER_DATE),
        REGION,
        CATEGORY
)

SELECT AI_COMPLETE(
    'llama3.1-70b',
    CONCAT(
        'You are a retail business analyst. ',
        'Summarize the following revenue trends for the latest six months available in the dataset. ',
        'Analyze revenue by region and category. ',
        'Identify the strongest and weakest regions or categories, important trends, and any notable changes over time. ',
        'Use the actual numbers provided. Keep the summary concise and business-focused. ',
        'Do not invent information. ',
        'Data: ',
        (
            SELECT LISTAGG(
                CONCAT(
                    'Month=', TO_VARCHAR(MONTH),
                    ', Region=', REGION,
                    ', Category=', CATEGORY,
                    ', Revenue=', TO_VARCHAR(ROUND(REVENUE, 2))
                ),
                '; '
            ) WITHIN GROUP (ORDER BY MONTH, REGION, CATEGORY)
            FROM revenue_data
        )
    )
) AS REVENUE_TREND_SUMMARY;


-- STEP 3: Prepare daily revenue by region for ML forecasting

CREATE OR REPLACE VIEW DAILY_REVENUE_BY_REGION AS
SELECT
    ORDER_DATE::TIMESTAMP_NTZ AS ORDER_DATE,
    REGION,
    SUM(PRICE * QUANTITY * (1 - DISCOUNT)) AS REVENUE
FROM RETAIL_AI_VIEW
GROUP BY
    ORDER_DATE,
    REGION
ORDER BY
    ORDER_DATE,
    REGION;

SELECT *
FROM DAILY_REVENUE_BY_REGION
LIMIT 20;


-- STEP 3B: Train ML forecasting model for daily revenue by region

CREATE OR REPLACE SNOWFLAKE.ML.FORECAST RETAIL_REVENUE_FORECAST(
    INPUT_DATA => TABLE(DAILY_REVENUE_BY_REGION),
    SERIES_COLNAME => 'REGION',
    TIMESTAMP_COLNAME => 'ORDER_DATE',
    TARGET_COLNAME => 'REVENUE',
    CONFIG_OBJECT => {
        'frequency': '1 day'
    }
);

--  30 day revenue forecast by region

CALL RETAIL_REVENUE_FORECAST!FORECAST(
    FORECASTING_PERIODS => 30
);

--View forecast results by region

SELECT
    SERIES AS REGION,
    TS AS FORECAST_DATE,
    FORECAST AS PREDICTED_REVENUE,
    LOWER_BOUND,
    UPPER_BOUND
FROM TABLE(
    RETAIL_REVENUE_FORECAST!FORECAST(
        FORECASTING_PERIODS => 30
    )
)
ORDER BY REGION, FORECAST_DATE;

--  Save 30day forecast results


CREATE OR REPLACE TABLE RETAIL_REVENUE_FORECAST_RESULTS AS
SELECT
    SERIES::STRING AS REGION,
    TS::TIMESTAMP AS FORECAST_DATE,
    FORECAST AS PREDICTED_REVENUE,
    LOWER_BOUND,
    UPPER_BOUND
FROM TABLE(
    RETAIL_REVENUE_FORECAST!FORECAST(
        FORECASTING_PERIODS => 30
    )
);

-- Verify saved forecast
SELECT *
FROM RETAIL_REVENUE_FORECAST_RESULTS
ORDER BY REGION, FORECAST_DATE;


--  Forecast summary by region

SELECT
    REGION,
    ROUND(AVG(PREDICTED_REVENUE), 2) AS AVG_FORECAST_REVENUE,
    ROUND(SUM(PREDICTED_REVENUE), 2) AS TOTAL_FORECAST_REVENUE,
    ROUND(MIN(PREDICTED_REVENUE), 2) AS MIN_FORECAST_REVENUE,
    ROUND(MAX(PREDICTED_REVENUE), 2) AS MAX_FORECAST_REVENUE
FROM RETAIL_REVENUE_FORECAST_RESULTS
GROUP BY REGION
ORDER BY TOTAL_FORECAST_REVENUE DESC;


--  Create forecast view for Streamlit

CREATE OR REPLACE VIEW RETAIL_REVENUE_FORECAST_VW AS
SELECT
    REGION,
    FORECAST_DATE,
    ROUND(PREDICTED_REVENUE, 2) AS PREDICTED_REVENUE,
    ROUND(LOWER_BOUND, 2) AS LOWER_BOUND,
    ROUND(UPPER_BOUND, 2) AS UPPER_BOUND
FROM RETAIL_REVENUE_FORECAST_RESULTS;

--verify
SELECT *
FROM RETAIL_REVENUE_FORECAST_VW
ORDER BY REGION, FORECAST_DATE
LIMIT 20;