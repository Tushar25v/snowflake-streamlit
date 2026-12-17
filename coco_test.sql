-- Sales analysis by product category and sub-category
-- Co-authored with CoCo

-- Total orders, quantity, sales, average discount, and avg sale per unit
-- broken down by category and sub-category, ordered by highest sales
SELECT
    CATEGORY,
    SUB_CATEGORY,
    COUNT(*) AS TOTAL_ORDERS,
    SUM(QUANTITY) AS TOTAL_QUANTITY,
    SUM(SALES) AS TOTAL_SALES,
    ROUND(AVG(DISCOUNT), 2) AS AVG_DISCOUNT,
    ROUND(SUM(SALES) / NULLIF(SUM(QUANTITY), 0), 2) AS AVG_SALE_PER_UNIT
FROM TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_TABLE
GROUP BY CATEGORY, SUB_CATEGORY
ORDER BY TOTAL_SALES DESC;

-- Total revenue by region, calculated as Price × Quantity × (1 - Discount)
SELECT
    REGION,
    SUM(PRICE * QUANTITY * (1 - DISCOUNT)) AS TOTAL_REVENUE
FROM TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_TABLE
GROUP BY REGION
ORDER BY TOTAL_REVENUE DESC;
