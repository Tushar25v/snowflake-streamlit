# Retail Analytics Capstone — Knowledge Transfer Guide

## 1. Purpose

This project demonstrates an end-to-end retail analytics workflow using Snowflake and Streamlit. It takes a retail CSV from a Snowflake stage, creates a raw landing table, transforms the records into an analytics table, and exposes the results through dashboards. Additional SQL explores Snowflake Cortex for policy search and AI responses, and Snowflake ML for a regional revenue forecast.

The main business questions the project is designed to answer include:

- Which cities, products, categories, regions, and customer segments contribute the most sales?
- How quickly are orders shipped, and how do shipping modes compare?
- What does recent revenue look like, and what might the next 30 days look like by region?
- What do the retail discount and shipping policy documents say?

## 2. Architecture at a glance

```text
Retail CSV
   │ upload
   ▼
RETAIL_SALES_STAGE ── COPY INTO ──► RETAIL_SALES_RAW
                                         │ clean/convert
                                         ▼
                                   RETAIL_TABLE
                                    │         │
                             analytics view  stream + task
                                    │         │ new raw rows
                                    ▼         └── MERGE into RETAIL_TABLE
                              RETAIL_AI_VIEW
                               │          │
                     Streamlit apps   daily aggregation → ML forecast

Policy text → RETAIL_POLICY_DOCS → Cortex Search → RETAIL_INSIGHTS_AGENT
```

The diagram describes the intended flow. The repository contains SQL experiments as well as the main setup statements, so use the run order and notes below instead of assuming every statement in every file is a clean, repeatable deployment script.

## 3. Repository map

| File or folder | Purpose |
|---|---|
| `Tushar_Capstone.sql` | Main Snowflake setup: database/schema, CSV format and stage, raw and curated tables, cleanup UDFs, stream/task, and `RETAIL_AI_VIEW`. |
| `ttvllm.sql` | Revenue trend analysis, an `AI_COMPLETE` summary example, regional daily aggregation, ML forecast model, results table, and forecast view. |
| `cortex_search_agane.sql` | Sample retail policy records, Cortex Search service, and a Cortex Agent configured to search policy documents. |
| `coco_test.sql` | Standalone category/subcategory and regional sales analysis queries. |
| `retail_data_quality.sql` | Read-only profiling, quality issue counts, exception samples, and duplicate order/product checks. |
| `Retail_sales_dashboard/streamlit_app.py` | Sales dashboard backed by `RETAIL_TABLE`, with shared filters, KPI cards, analysis tabs, and CSV exports. |
| `Retail_revenue_dashboard/streamlit_app.py` | Revenue, forecast, filters, and Cortex Agent dashboard. |

## 4. Main Snowflake objects

All main objects are intended to live in `TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA`.

| Object | Role |
|---|---|
| `RETAIL_CSV_FORMAT` | Reads comma-separated CSV data, skips the header, and handles quoted fields. |
| `RETAIL_SALES_STAGE` | Internal Snowflake stage where the input CSV is uploaded. |
| `RETAIL_SALES_RAW` | Landing table holding source-shaped fields and text dates. |
| `GET_ORDER_YEAR`, `GET_DAYS_TO_SHIP`, `CLEAN_CUSTOMER_ID`, `CLEAN_ORDER_ID`, `CLEAN_PRODUCT_ID`, `CALCULATE_SALES` | SQL UDFs used by the transformation and/or task. |
| `RETAIL_TABLE` | Curated, typed table queried by the sales dashboard and used as the foundation for the AI/ML view. |
| `RETAIL_SALES_STREAM` | Captures changes made to the raw table for incremental processing. |
| `PROCESS_RETAIL_SALES` | Scheduled task that reads stream inserts and merges rows into the curated table. |
| `RETAIL_AI_VIEW` | Analytics view with curated columns and a calculated `REVENUE` field. |
| `DAILY_REVENUE_BY_REGION` | Aggregates revenue by order date and region for forecasting. |
| `RETAIL_REVENUE_FORECAST` | Snowflake ML forecast model. |
| `RETAIL_REVENUE_FORECAST_RESULTS`, `RETAIL_REVENUE_FORECAST_VW` | Stored 30-day forecast output and dashboard-facing view. |
| `RETAIL_POLICY_DOCS`, `RETAIL_POLICY_SEARCH`, `RETAIL_INSIGHTS_AGENT` | Policy knowledge base, search service, and agent. |

## 5. Before starting

Ask the project owner or Snowflake administrator for:

1. Access to the Snowflake account, the intended role, and a warehouse with permission to run queries, tasks, Cortex Search, and ML forecasting as required.
2. The retail source CSV. The main SQL expects it at `@RETAIL_SALES_STAGE/Data_Source_Capstone_Project.csv`.
3. Confirmation of the intended warehouse. The task and Cortex Search SQL name `KANGAROO04_WH`; change this to a warehouse that exists and that your role can use.
4. The intended Streamlit runtime. Both apps call `get_active_session()`, which expects an active Snowpark session. The code is suited to a Snowflake-hosted Streamlit environment; local execution needs a configured Snowflake session instead.
5. Whether the Snowflake environment supports the Cortex and `SNOWFLAKE.ML.FORECAST` features used here.

The repository does not include the source CSV, a dependency manifest, or account-specific role/warehouse setup. Do not assume those are already provisioned.

## 6. End-to-end setup workflow

### Step 1 — Select the Snowflake context

Open a worksheet in the target account. Confirm the role and warehouse you will use, then create/use the project database and schema. The main script starts with:

```sql
CREATE DATABASE TUSHAR_RETAIL_DB;
CREATE SCHEMA TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA;
```

The script then selects the database and schema. If these objects already exist, understand the effect of each `CREATE OR REPLACE` before rerunning it.

### Step 2 — Create the CSV format and stage

The script creates `RETAIL_CSV_FORMAT` and `RETAIL_SALES_STAGE`. Upload the input file to the stage with the exact name/path expected by the SQL. In Snowsight, use the stage's file upload action, or use your team's approved Snowflake CLI/SnowSQL workflow.

Confirm the file is present:

```sql
LIST @RETAIL_SALES_STAGE;
```

Preview a few staged rows before loading. If the preview columns look shifted, verify the CSV delimiter, header, quote handling, and number of source columns before proceeding.

### Step 3 — Create and load the raw table

Create `RETAIL_SALES_RAW` and load the staged CSV with `COPY INTO`. Review the COPY result for loaded, skipped, and error counts, then check:

```sql
SELECT COUNT(*) FROM RETAIL_SALES_RAW;
SELECT * FROM RETAIL_SALES_RAW LIMIT 10;
```

Compare the loaded row count with the source file if you know its expected size. Investigate rejected rows rather than treating a successful statement as proof that every row loaded correctly.

### Step 4 — Create transformation functions

The UDFs clean numeric IDs, derive an order year from the order ID, calculate shipping duration, and calculate sales. The script includes many exploratory `SELECT` statements testing date formats and function behavior. These are useful for learning/debugging, but they are not all required deployment steps.

Before transforming data, confirm that the source dates parse into real dates and that IDs contain digits the cleanup functions can convert. If the source date format changes, update the parsing logic and verify it with sample rows.

### Step 5 — Populate `RETAIL_TABLE`

The curated table stores dates as `DATE`, IDs and numeric measures as numbers, and descriptive fields as strings. Its transformation converts dates, cleans IDs, computes `DAYS_TO_SHIP`, and sets `PRICE` from source `SALES / QUANTITY` while retaining `SALES`.

After loading, check row counts and inspect sample data:

```sql
SELECT COUNT(*) FROM RETAIL_TABLE;
SELECT * FROM RETAIL_TABLE LIMIT 10;
```

The project defines `REVENUE` in `RETAIL_AI_VIEW` as `PRICE * QUANTITY * (1 - DISCOUNT)`. Confirm this definition matches the business meaning of the source `SALES` field before using it for financial reporting.

### Step 6 — Run data quality checks

Run `retail_data_quality.sql` after `RETAIL_TABLE` exists. Review the table profile, issue counts, sample exception rows, and duplicate order/product combinations. A repeated order ID alone is not necessarily a duplicate: one order may contain multiple product lines.

Resolve or document material issues before trusting dashboard totals and forecasts.

### Step 7 — Set up incremental processing

The main script creates `RETAIL_SALES_STREAM` on the raw table and `PROCESS_RETAIL_SALES`, a scheduled task that merges stream inserts into `RETAIL_TABLE`. The task uses `KANGAROO04_WH` and a daily UTC schedule, and it is explicitly resumed later in the script.

Check the task definition, warehouse, owner role, schedule, and state before enabling it. A task only processes change records captured by the stream; it does not automatically backfill the original raw table. The initial `INSERT INTO RETAIL_TABLE ... SELECT ... FROM RETAIL_SALES_RAW` is the separate initial load.

The main SQL also contains a test insert into the raw table. Treat that as a test only; do not run it against production data because it copies a raw row and can create extra data to process.

### Step 8 — Create the analytics view

Create `RETAIL_AI_VIEW` after the curated table is populated. It exposes fields used for reporting and calculates revenue. Confirm the view resolves and returns expected values:

```sql
SELECT *
FROM TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_AI_VIEW
LIMIT 10;
```

### Step 9 — Generate the forecast (optional capability)

Run `ttvllm.sql` after `RETAIL_AI_VIEW` exists and the account/role is entitled to use Snowflake ML. The intended sequence is:

1. Inspect recent revenue and optionally run the `AI_COMPLETE` trend-summary example.
2. Create `DAILY_REVENUE_BY_REGION`.
3. Train/create `RETAIL_REVENUE_FORECAST` using region as the series and date as the timestamp.
4. Generate a 30-day forecast.
5. Save it to `RETAIL_REVENUE_FORECAST_RESULTS` and create `RETAIL_REVENUE_FORECAST_VW`.
6. Inspect the forecast view before opening the revenue dashboard.

The forecast view is a dependency of `Retail_revenue_dashboard/streamlit_app.py`. If the model or results table is missing, that dashboard's forecast query will fail.

### Step 10 — Set up policy search and agent (optional capability)

Run `cortex_search_agane.sql` after selecting the project database/schema and confirming Cortex Search and Agent permissions. It inserts sample policy text into `RETAIL_POLICY_DOCS`, creates `RETAIL_POLICY_SEARCH`, and creates `RETAIL_INSIGHTS_AGENT`. Test the service and agent with the examples in the script.

The current agent specification describes a Cortex Search tool for policy documents. The revenue dashboard also asks the agent questions about sales data, but the checked-in specification does not define a data-analysis tool for those questions. Treat policy Q&A as the configured capability until the agent configuration and dashboard behavior are reconciled and validated.

### Step 11 — Open the dashboards

Both applications read Snowflake directly using `get_active_session()`; they do not load a local CSV.

- `Retail_sales_dashboard/streamlit_app.py` queries `RETAIL_TABLE` for city, shipping, segment, customer, and product analyses. Region, category, and order-date filters apply across all sections; the dashboard also has four summary KPIs, tabbed views, CSV downloads, order-level average order value, and distinct-order repeat customer counts.
- `Retail_revenue_dashboard/streamlit_app.py` queries `RETAIL_AI_VIEW` and `RETAIL_REVENUE_FORECAST_VW`, and calls the named Cortex Agent for chat.

Open/run each app in the project's intended Snowflake Streamlit environment, or configure an equivalent Snowpark session before using it locally. Confirm the selected role can select from all referenced tables/views and invoke the required agent. Use a narrow date/region/category filter first, then compare one dashboard value with a direct SQL query.

## 7. File execution order

For a fresh environment, the intended high-level order is:

1. `Tushar_Capstone.sql` — review and run the setup/load/transform sections in order; inspect the exploratory and test statements before execution.
2. `retail_data_quality.sql` — profile and validate `RETAIL_TABLE`.
3. `ttvllm.sql` — only if enabling the revenue forecast and Cortex summary examples.
4. `cortex_search_agane.sql` — only if enabling policy search and the agent.
5. Open both Streamlit apps after their Snowflake dependencies exist.
6. Use `coco_test.sql` for ad hoc sales analysis.

Do not blindly run all files from top to bottom. Some scripts create or replace objects, contain test inserts, or assume an object from an earlier step already exists.

## 8. Important rerun and operational notes

- `CREATE OR REPLACE` drops/recreates the target object. Re-running setup can replace tables/views/services and may remove their current contents or settings.
- `Tushar_Capstone.sql` defines `RETAIL_SALES_RAW` more than once and includes an exploratory first load plus a later table definition/load. Review those sections and use the intended final column layout when preparing a clean deployment.
- The same script contains multiple scratch queries and a test insert. Separate those from production execution.
- A full initial load and stream/task processing are different paths. Avoid loading the same source rows through both paths without checking the merge key and row counts.
- The task's merge key is `ORDER_ID` plus `PRODUCT_ID`; confirm that pair is unique for the incoming data. The quality SQL helps identify repeats.
- `ttvllm.sql` contains a standalone `MAX(ORDER_DATE)` example wrapped in triple single quotes. In Snowflake, that block is not a normal SQL comment; skip or correct that statement if the worksheet reports a syntax error.
- Object names are hard-coded in the Python apps. If database/schema names change, update both applications and the SQL consistently.
- SQL files assume an active database/schema in some places and use fully qualified names in others. Set the context explicitly when debugging object-not-found errors.

## 9. Common troubleshooting guide

| Symptom | Checks to make |
|---|---|
| Stage file not found | Run `LIST @RETAIL_SALES_STAGE`; check exact filename, case, and folder path. |
| CSV preview columns are wrong | Verify delimiter, header row, quotes, and the expected field count; inspect the raw file. |
| `COPY INTO` loads fewer rows than expected | Inspect COPY results and load history; review rejected rows and file format options. |
| Date conversion returns null or fails | Compare source date strings to the accepted formats in the transformation; test samples with `TRY_TO_DATE`. |
| UDF conversion fails on IDs | Inspect raw IDs for empty strings or values with no digits before casting cleaned strings to numbers. |
| Task does not run | Check that it is resumed, the warehouse exists, the role owns/has task privileges, the stream has data, and task history shows no error. |
| Stream has no rows | Confirm it was created before the source changes you expect it to capture; initial existing data needs the separate initial load. |
| Dashboard says object does not exist | Confirm the object was created in the exact database/schema hard-coded in the app and that the app role has access. |
| Dashboard cannot get active Snowpark session | Run it in a Snowflake-hosted Streamlit environment or configure a Snowflake connection for local use. |
| Forecast page/query fails | Confirm `DAILY_REVENUE_BY_REGION`, model, results table, and forecast view exist; verify ML feature/role access. |
| Cortex chat errors or answers only policies | Confirm the agent and search service exist and are accessible; note that the checked-in agent specification only configures policy search. |

## 10. Handover checklist for the next engineer

- [ ] Snowflake account, role, warehouse, database, and schema are documented.
- [ ] Source CSV location, expected filename, and expected row count are known.
- [ ] Stage upload and COPY results have been checked.
- [ ] Raw and curated row counts have been compared and transformations sampled.
- [ ] Data quality exceptions have been reviewed or accepted with an explanation.
- [ ] Stream/task ownership, warehouse, schedule, state, and task history have been checked.
- [ ] AI view and forecast dependencies exist if the revenue app is in scope.
- [ ] Cortex policy search and agent are tested if chat is in scope.
- [ ] Both dashboards open with the intended role and return values consistent with Snowflake SQL.
- [ ] Any changes to hard-coded object names, warehouse names, or source file paths are recorded.

## 11. Suggested first-day walkthrough

1. Read this guide and map the repository files to the architecture diagram.
2. In Snowflake, locate the database/schema and inspect the existing tables, views, stream, and task before changing anything.
3. Query row counts and a handful of records from `RETAIL_SALES_RAW`, `RETAIL_TABLE`, and `RETAIL_AI_VIEW`.
4. Run the data quality script and discuss any exceptions with the project owner.
5. Trace one dashboard KPI back to its SQL query and underlying table/view.
6. Review task history and forecast/agent status only if those capabilities are in scope.
7. Make changes first in a development schema or isolated environment, then document the validated run steps for the team.

## 12. Glossary

- **Stage:** Snowflake location for files before loading them into a table.
- **Raw/landing table:** Data stored close to its source format for traceability and transformation.
- **Curated table:** Typed, cleaned data prepared for downstream analysis.
- **View:** Saved query that exposes a reusable analytics shape without copying the underlying rows.
- **Stream:** Change tracking object that exposes table changes for incremental processing.
- **Task:** Scheduled Snowflake operation; here, it consumes stream rows and merges them into the curated table.
- **Cortex Search:** Snowflake service used here to retrieve relevant text from retail policy documents.
- **Forecast:** Model output for future dates with predicted revenue and lower/upper bounds.

## 13. Data and KPI dictionary

The curated table is at **product-line grain**: an order can appear in several rows when it contains several products. Keep that grain in mind when reading averages and customer/order counts.

| Metric | Current project calculation | Grain and meaning | Interpretation note |
|---|---|---|---|
| Sales | `SUM(RETAIL_TABLE.SALES)` | Sales summed across product lines in the selected group. `SALES` is carried from the source and reconstructed as `PRICE × QUANTITY`. | Treat as the project's source sales measure. It does not apply the dashboard's discount adjustment. |
| Revenue | `SUM(PRICE × QUANTITY × (1 - DISCOUNT))` in `RETAIL_AI_VIEW` | Discount-adjusted value calculated per product line, then summed by date, region, category, or other selected dimensions. | Confirm that the source sales/price and discount fields are defined this way by the business before using it as a financial figure. |
| Average discount | `AVG(DISCOUNT)` in the revenue dashboard | Arithmetic mean across the filtered product-line rows. | This is line-weighted, not an order-weighted or sales-weighted discount. |
| Average order value by segment | The sales app sums `SALES` per `ORDER_ID` and `SEGMENT`, then averages those order totals by segment. | Mean order-level sales for each segment. | Confirm that an order maps to a single segment before using the segment breakdown. |
| Repeat customers | The sales app groups by `CUSTOMER_ID` and keeps customers with `COUNT(DISTINCT ORDER_ID) > 1`. | Customers with more than one distinct order in the active filters. | The selected date, region, and category filters define the period and sales being counted. |
| Product order count | The product scatter plot uses `COUNT(DISTINCT ORDER_ID)` by product. | Unique orders containing each product. | A single order counts once for each product it contains. |
| 30-day forecast revenue | Forecast model targets daily regional `REVENUE` from `DAILY_REVENUE_BY_REGION`; the KPI sums predictions for the selected regions. | Predicted regional daily revenue over the model's forecast horizon. | It is a model estimate, not actual revenue. In the current dashboard, category and historical date filters do not change this forecast KPI. Check forecast dates and bounds before comparing it with historical results. |

### Recommended SQL for order-level metrics

These examples first aggregate product lines to the order level. Check that each order maps to one segment before using the segment grouping.

```sql
-- True average order value by segment using source SALES
SELECT
    SEGMENT,
    AVG(ORDER_SALES) AS AVG_ORDER_VALUE
FROM (
    SELECT
        ORDER_ID,
        SEGMENT,
        SUM(SALES) AS ORDER_SALES
    FROM TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_TABLE
    GROUP BY ORDER_ID, SEGMENT
)
GROUP BY SEGMENT;

-- Count customers with more than one distinct order
SELECT COUNT(*) AS REPEAT_CUSTOMERS
FROM (
    SELECT CUSTOMER_ID
    FROM TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_TABLE
    WHERE CUSTOMER_ID IS NOT NULL
    GROUP BY CUSTOMER_ID
    HAVING COUNT(DISTINCT ORDER_ID) > 1
);
```

When a dashboard label or business definition changes, update the query and this dictionary together so the chart, calculation, and KT guide stay aligned.
