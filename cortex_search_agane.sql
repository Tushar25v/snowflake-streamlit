-- Cortex Agent with Search and Analyst tools
-- Co-authored with CoCo
USE DATABASE TUSHAR_RETAIL_DB;
USE SCHEMA TUSHAR_RETAIL_SCHEMA;

CREATE OR REPLACE TABLE RETAIL_POLICY_DOCS (
    DOC_ID NUMBER,
    TITLE STRING,
    CATEGORY STRING,
    CONTENT STRING
);

INSERT INTO RETAIL_POLICY_DOCS VALUES
(
    1,
    'Discount Policy',
    'Discount',
    'Discount policy for retail orders: Discounts above 40 percent require manager approval. Furniture orders with discounts above 30 percent should be reviewed by a regional sales manager. Discounts of 20 percent or less can normally be applied without additional approval. Any unusually high discount must be checked for pricing errors before the order is finalized.'
),
(
    2,
    'Shipping Rules',
    'Shipping',
    'Shipping rules for retail orders: Standard shipping is available for normal orders. Large Furniture orders may require special delivery arrangements. Customers should be informed about expected delivery times before the order is finalized. Expedited shipping may have additional charges.'
);

SELECT * FROM RETAIL_POLICY_DOCS;


--Create Cortex Search Service

CREATE OR REPLACE CORTEX SEARCH SERVICE RETAIL_POLICY_SEARCH
ON CONTENT
ATTRIBUTES TITLE, CATEGORY
WAREHOUSE = KANGAROO04_WH
TARGET_LAG = '1 minute'
AS
(
    SELECT
        DOC_ID,
        TITLE,
        CATEGORY,
        CONTENT
    FROM RETAIL_POLICY_DOCS
);

--test cortex search
SELECT PARSE_JSON(
    SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
        'RETAIL_POLICY_SEARCH',
        '{
            "query": "What is the policy for high Discount orders in Furniture Category?",
            "columns": ["TITLE", "CATEGORY", "CONTENT"],
            "limit": 2
        }'
    )
) AS SEARCH_RESULTS;

--Check your Semantic Views
SHOW SEMANTIC VIEWS
IN SCHEMA TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA;

--Create the Agent (using Cortex Search only - cortex_analyst_text_to_sql has a known issue causing error 391920)
CREATE OR REPLACE AGENT RETAIL_INSIGHTS_AGENT
COMMENT = 'Retail Sales Insights Agent using Cortex Analyst and Cortex Search'
PROFILE = '{
  "display_name": "Retail Sales Insights Agent",
  "avatar": "business-icon.png",
  "color": "blue"
}'
FROM SPECIFICATION
$$

models:
  orchestration: claude-sonnet-4-5

orchestration:
  budget:
    seconds: 60
    tokens: 16000

instructions:
  response: "You are a retail sales assistant. Give clear, concise answers based only on the available business data and policy documents."
  orchestration: "Use RetailPolicySearch for questions about discount policies, shipping rules, and other policy documents."
  sample_questions:
    - question: "What is the policy for high discount orders in Furniture?"
    - question: "What are the shipping rules?"

tools:
  - tool_spec:
      type: "cortex_search"
      name: "RetailPolicySearch"
      description: "Searches retail discount policies and shipping rules."

tool_resources:
  RetailPolicySearch:
    name: "TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_POLICY_SEARCH"
    max_results: 5
    title_column: "TITLE"
    id_column: "DOC_ID"

$$;



SELECT
    TRY_PARSE_JSON(
        SNOWFLAKE.CORTEX.DATA_AGENT_RUN(
            'TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_INSIGHTS_AGENT',
            $${
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": "What are the shipping rules?"
                            }
                        ]
                    }
                ]
            }$$,
            TRUE
        )
    ) AS RESPONSE;

DESCRIBE AGENT
TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_INSIGHTS_AGENT;


SHOW AGENTS
IN SCHEMA TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA;
--test
