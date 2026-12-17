import streamlit as st
import pandas as pd
import altair as alt
import json
from snowflake.snowpark.context import get_active_session


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="Retail Revenue & Forecast Dashboard",
    page_icon="📊",
    layout="wide"
)


# ============================================================
# SNOWFLAKE SESSION
# ============================================================

session = get_active_session()


# ============================================================
# OBJECT NAMES
# ============================================================

AI_VIEW = "TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_AI_VIEW"

FORECAST_VIEW = (
    "TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_REVENUE_FORECAST_VW"
)

AGENT_NAME = (
    "TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_INSIGHTS_AGENT"
)


# ============================================================
# TITLE
# ============================================================

st.title("📊 Retail Revenue & Forecast Dashboard")

st.caption(
    "Retail sales analysis, forecasting and Cortex AI insights"
)


# ============================================================
# LOAD BASIC FILTER VALUES
# ============================================================

filter_query = f"""
SELECT
    REGION,
    CATEGORY,
    MIN(ORDER_DATE) AS MIN_DATE,
    MAX(ORDER_DATE) AS MAX_DATE
FROM {AI_VIEW}
GROUP BY REGION, CATEGORY
"""

filter_df = session.sql(filter_query).to_pandas()

if filter_df.empty:
    st.warning("No retail sales data found.")
    st.stop()


regions = sorted(
    filter_df["REGION"]
    .dropna()
    .unique()
    .tolist()
)

categories = sorted(
    filter_df["CATEGORY"]
    .dropna()
    .unique()
    .tolist()
)


# ============================================================
# SIDEBAR FILTERS
# ============================================================

st.sidebar.header("🔎 Filters")

selected_regions = st.sidebar.multiselect(
    "Region",
    options=regions,
    default=regions
)

selected_categories = st.sidebar.multiselect(
    "Category",
    options=categories,
    default=categories
)


# Get overall date range

date_query = f"""
SELECT
    MIN(ORDER_DATE) AS MIN_DATE,
    MAX(ORDER_DATE) AS MAX_DATE
FROM {AI_VIEW}
"""

date_df = session.sql(date_query).to_pandas()

min_date = pd.to_datetime(
    date_df.iloc[0]["MIN_DATE"]
).date()

max_date = pd.to_datetime(
    date_df.iloc[0]["MAX_DATE"]
).date()


selected_dates = st.sidebar.date_input(
    "Order Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)


# Make sure date range contains two dates

if isinstance(selected_dates, tuple) and len(selected_dates) == 2:

    start_date = selected_dates[0]
    end_date = selected_dates[1]

else:

    start_date = min_date
    end_date = max_date


# ============================================================
# SQL FILTER CONDITIONS
# ============================================================

region_filter = ""

if selected_regions:

    region_values = ", ".join(
        "'" + str(x).replace("'", "''") + "'"
        for x in selected_regions
    )

    region_filter = f"""
        AND REGION IN ({region_values})
    """

else:

    region_filter = "AND 1 = 0"


category_filter = ""

if selected_categories:

    category_values = ", ".join(
        "'" + str(x).replace("'", "''") + "'"
        for x in selected_categories
    )

    category_filter = f"""
        AND CATEGORY IN ({category_values})
    """

else:

    category_filter = "AND 1 = 0"


date_filter = f"""
    AND ORDER_DATE BETWEEN
        '{start_date}'
        AND '{end_date}'
"""


# ============================================================
# LOAD FILTERED HISTORICAL DATA
# ============================================================

historical_query = f"""
SELECT
    ORDER_DATE,
    REGION,
    CATEGORY,
    PRICE,
    QUANTITY,
    DISCOUNT,
    PRICE * QUANTITY * (1 - DISCOUNT) AS REVENUE
FROM {AI_VIEW}
WHERE 1 = 1
    {region_filter}
    {category_filter}
    {date_filter}
ORDER BY ORDER_DATE, REGION, CATEGORY
"""

historical_df = session.sql(
    historical_query
).to_pandas()


# ============================================================
# PREPARE HISTORICAL DATA
# ============================================================

if historical_df.empty:

    st.warning(
        "No data matches the selected filters."
    )

else:

    historical_df["ORDER_DATE"] = pd.to_datetime(
        historical_df["ORDER_DATE"]
    )

    historical_df["MONTH"] = (
        historical_df["ORDER_DATE"]
        .dt.to_period("M")
        .dt.to_timestamp()
    )


# ============================================================
# LOAD FORECAST DATA
# ============================================================

forecast_query = f"""
SELECT
    REGION,
    FORECAST_DATE,
    PREDICTED_REVENUE,
    LOWER_BOUND,
    UPPER_BOUND
FROM {FORECAST_VIEW}
ORDER BY REGION, FORECAST_DATE
"""

forecast_df = session.sql(
    forecast_query
).to_pandas()


# ============================================================
# PREPARE FORECAST DATA
# ============================================================

if not forecast_df.empty:

    forecast_df["FORECAST_DATE"] = pd.to_datetime(
        forecast_df["FORECAST_DATE"]
    )

    # Apply region filter to forecast

    if selected_regions:

        forecast_df = forecast_df[
            forecast_df["REGION"].isin(selected_regions)
        ]

    else:

        forecast_df = forecast_df.iloc[0:0]


# ============================================================
# KPI SECTION
# ============================================================

st.subheader("📌 Key Metrics")


if historical_df.empty:

    total_revenue = 0
    average_discount = 0
    top_category = "N/A"

else:

    total_revenue = historical_df["REVENUE"].sum()

    average_discount = (
        historical_df["DISCOUNT"].mean()
    )

    category_revenue = (
        historical_df
        .groupby("CATEGORY")["REVENUE"]
        .sum()
        .sort_values(ascending=False)
    )

    if not category_revenue.empty:

        top_category = category_revenue.index[0]

    else:

        top_category = "N/A"


if forecast_df.empty:

    forecast_total = 0

else:

    forecast_total = (
        forecast_df["PREDICTED_REVENUE"].sum()
    )


kpi1, kpi2, kpi3, kpi4 = st.columns(4)


kpi1.metric(
    "Total Revenue",
    f"${total_revenue:,.2f}"
)


kpi2.metric(
    "Average Discount",
    f"{average_discount:.2%}"
)


kpi3.metric(
    "Top Category by Revenue",
    top_category
)


kpi4.metric(
    "30-Day Forecast",
    f"${forecast_total:,.2f}"
)


st.divider()


# ============================================================
# CORTEX AGENT CHAT
# ============================================================

st.subheader("🤖 Retail AI Assistant")

st.caption(
    "Ask questions about retail sales, revenue, categories, "
    "regions, discounts, shipping or discount policies."
)


if "chat_messages" not in st.session_state:

    st.session_state.chat_messages = []


# Display previous messages

for message in st.session_state.chat_messages:

    with st.chat_message(message["role"]):

        st.markdown(
            message["content"]
        )


user_question = st.chat_input(
    "Ask a question about your retail data..."
)


if user_question:

    # Display user question

    st.session_state.chat_messages.append(
        {
            "role": "user",
            "content": user_question
        }
    )

    with st.chat_message("user"):

        st.markdown(user_question)


    with st.chat_message("assistant"):

        with st.spinner(
            "Cortex Agent is analyzing..."
        ):

            try:

                request_body = json.dumps(
                    {
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": user_question
                                    }
                                ]
                            }
                        ]
                    }
                )


                agent_query = f"""
                SELECT
                    SNOWFLAKE.CORTEX.DATA_AGENT_RUN(
                        '{AGENT_NAME}',
                        $$ {request_body} $$
                    ) AS RESPONSE
                """


                result_df = session.sql(
                    agent_query
                ).to_pandas()


                response_raw = (
                    result_df.iloc[0]["RESPONSE"]
                )


                # Convert Snowflake response to Python object

                if isinstance(
                    response_raw,
                    str
                ):

                    response_json = json.loads(
                        response_raw
                    )

                else:

                    response_json = response_raw


                # Extract assistant text

                answer = None


                if isinstance(
                    response_json,
                    dict
                ):

                    content = response_json.get(
                        "content",
                        []
                    )


                    for item in content:

                        if (
                            isinstance(item, dict)
                            and item.get("type") == "text"
                        ):

                            answer = item.get(
                                "text"
                            )

                            break


                if not answer:

                    answer = str(
                        response_json
                    )


                st.markdown(answer)


                st.session_state.chat_messages.append(
                    {
                        "role": "assistant",
                        "content": answer
                    }
                )


            except Exception as e:

                error_message = (
                    "The Cortex Agent could not complete "
                    "the request.\n\n"
                    f"Error: {str(e)}"
                )

                st.error(error_message)

                st.session_state.chat_messages.append(
                    {
                        "role": "assistant",
                        "content": error_message
                    }
                )


st.divider()


# ============================================================
# HISTORICAL REVENUE TREND
# ============================================================

if not historical_df.empty:

    st.subheader(
        "📈 Historical Revenue Trend"
    )


    monthly_revenue = (
        historical_df
        .groupby(
            "MONTH",
            as_index=False
        )["REVENUE"]
        .sum()
    )


    monthly_chart = (
        alt.Chart(monthly_revenue)
        .mark_line(point=True)
        .encode(

            x=alt.X(
                "MONTH:T",
                title="Month"
            ),

            y=alt.Y(
                "REVENUE:Q",
                title="Revenue"
            ),

            tooltip=[
                alt.Tooltip(
                    "MONTH:T",
                    title="Month"
                ),

                alt.Tooltip(
                    "REVENUE:Q",
                    title="Revenue",
                    format=",.2f"
                )
            ]
        )
        .properties(
            height=400
        )
    )


    st.altair_chart(
        monthly_chart,
        use_container_width=True
    )


# ============================================================
# REVENUE BY REGION
# ============================================================

if not historical_df.empty:

    st.subheader(
        "🌎 Revenue by Region"
    )


    region_revenue = (
        historical_df
        .groupby(
            "REGION",
            as_index=False
        )["REVENUE"]
        .sum()
    )


    region_chart = (
        alt.Chart(region_revenue)
        .mark_bar()
        .encode(

            x=alt.X(
                "REGION:N",
                title="Region"
            ),

            y=alt.Y(
                "REVENUE:Q",
                title="Revenue"
            ),

            tooltip=[
                alt.Tooltip(
                    "REGION:N",
                    title="Region"
                ),

                alt.Tooltip(
                    "REVENUE:Q",
                    title="Revenue",
                    format=",.2f"
                )
            ]
        )
        .properties(
            height=400
        )
    )


    st.altair_chart(
        region_chart,
        use_container_width=True
    )


# ============================================================
# REVENUE BY CATEGORY
# ============================================================

if not historical_df.empty:

    st.subheader(
        "🛍️ Revenue by Category"
    )


    category_revenue_df = (
        historical_df
        .groupby(
            "CATEGORY",
            as_index=False
        )["REVENUE"]
        .sum()
        .sort_values(
            "REVENUE",
            ascending=False
        )
    )


    category_chart = (
        alt.Chart(category_revenue_df)
        .mark_bar()
        .encode(

            x=alt.X(
                "CATEGORY:N",
                title="Category",
                sort="-y"
            ),

            y=alt.Y(
                "REVENUE:Q",
                title="Revenue"
            ),

            tooltip=[
                alt.Tooltip(
                    "CATEGORY:N",
                    title="Category"
                ),

                alt.Tooltip(
                    "REVENUE:Q",
                    title="Revenue",
                    format=",.2f"
                )
            ]
        )
        .properties(
            height=400
        )
    )


    st.altair_chart(
        category_chart,
        use_container_width=True
    )


# ============================================================
# 30-DAY FORECAST BY REGION
# ============================================================

if not forecast_df.empty:

    st.subheader(
        "🔮 30-Day Revenue Forecast by Region"
    )


    forecast_region = (
        forecast_df
        .groupby(
            "REGION",
            as_index=False
        )["PREDICTED_REVENUE"]
        .sum()
        .sort_values(
            "PREDICTED_REVENUE",
            ascending=False
        )
    )


    forecast_region_chart = (
        alt.Chart(forecast_region)
        .mark_bar()
        .encode(

            x=alt.X(
                "REGION:N",
                title="Region",
                sort="-y"
            ),

            y=alt.Y(
                "PREDICTED_REVENUE:Q",
                title="Predicted Revenue"
            ),

            tooltip=[
                alt.Tooltip(
                    "REGION:N",
                    title="Region"
                ),

                alt.Tooltip(
                    "PREDICTED_REVENUE:Q",
                    title="Predicted Revenue",
                    format=",.2f"
                )
            ]
        )
        .properties(
            height=400
        )
    )


    st.altair_chart(
        forecast_region_chart,
        use_container_width=True
    )


# ============================================================
# DAILY FORECAST TREND
# ============================================================

if not forecast_df.empty:

    st.subheader(
        "📅 30-Day Forecast Trend"
    )


    forecast_daily = (
        forecast_df
        .groupby(
            "FORECAST_DATE",
            as_index=False
        )
        .agg(

            PREDICTED_REVENUE=(
                "PREDICTED_REVENUE",
                "sum"
            ),

            LOWER_BOUND=(
                "LOWER_BOUND",
                "sum"
            ),

            UPPER_BOUND=(
                "UPPER_BOUND",
                "sum"
            )
        )
    )


    forecast_line = (
        alt.Chart(forecast_daily)
        .mark_line(point=True)
        .encode(

            x=alt.X(
                "FORECAST_DATE:T",
                title="Forecast Date"
            ),

            y=alt.Y(
                "PREDICTED_REVENUE:Q",
                title="Predicted Revenue"
            ),

            tooltip=[

                alt.Tooltip(
                    "FORECAST_DATE:T",
                    title="Forecast Date"
                ),

                alt.Tooltip(
                    "PREDICTED_REVENUE:Q",
                    title="Predicted Revenue",
                    format=",.2f"
                ),

                alt.Tooltip(
                    "LOWER_BOUND:Q",
                    title="Lower Bound",
                    format=",.2f"
                ),

                alt.Tooltip(
                    "UPPER_BOUND:Q",
                    title="Upper Bound",
                    format=",.2f"
                )
            ]
        )
        .properties(
            height=400
        )
    )


    st.altair_chart(
        forecast_line,
        use_container_width=True
    )


# ============================================================
# REGIONAL FORECAST DETAILS
# ============================================================

if not forecast_df.empty:

    st.subheader(
        "🎯 Regional Forecast Details"
    )


    forecast_regions = sorted(
        forecast_df["REGION"]
        .dropna()
        .unique()
        .tolist()
    )


    if forecast_regions:

        selected_forecast_region = st.selectbox(
            "Forecast Region",
            forecast_regions
        )


        selected_forecast = forecast_df[
            forecast_df["REGION"]
            == selected_forecast_region
        ].copy()


        regional_chart = (
            alt.Chart(selected_forecast)
            .mark_line(point=True)
            .encode(

                x=alt.X(
                    "FORECAST_DATE:T",
                    title="Forecast Date"
                ),

                y=alt.Y(
                    "PREDICTED_REVENUE:Q",
                    title="Predicted Revenue"
                ),

                tooltip=[

                    alt.Tooltip(
                        "FORECAST_DATE:T",
                        title="Date"
                    ),

                    alt.Tooltip(
                        "PREDICTED_REVENUE:Q",
                        title="Predicted Revenue",
                        format=",.2f"
                    ),

                    alt.Tooltip(
                        "LOWER_BOUND:Q",
                        title="Lower Bound",
                        format=",.2f"
                    ),

                    alt.Tooltip(
                        "UPPER_BOUND:Q",
                        title="Upper Bound",
                        format=",.2f"
                    )
                ]
            )
            .properties(
                title=(
                    f"{selected_forecast_region} "
                    f"- 30-Day Revenue Forecast"
                ),
                height=400
            )
        )


        st.altair_chart(
            regional_chart,
            use_container_width=True
        )


# ============================================================
# FORECAST DATA TABLE
# ============================================================

if not forecast_df.empty:

    st.subheader(
        "📋 Forecast Details"
    )


    display_forecast = forecast_df.copy()


    display_forecast[
        "PREDICTED_REVENUE"
    ] = (
        display_forecast[
            "PREDICTED_REVENUE"
        ].round(2)
    )


    display_forecast[
        "LOWER_BOUND"
    ] = (
        display_forecast[
            "LOWER_BOUND"
        ].round(2)
    )


    display_forecast[
        "UPPER_BOUND"
    ] = (
        display_forecast[
            "UPPER_BOUND"
        ].round(2)
    )


    st.dataframe(
        display_forecast,
        use_container_width=True,
        hide_index=True
    )


# ============================================================
# FOOTER
# ============================================================

st.success(
    "Retail analytics, forecasting, filters, KPI metrics "
    "and Cortex AI interface loaded successfully."
)