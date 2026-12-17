import altair as alt
import pandas as pd
import streamlit as st
from snowflake.snowpark.context import get_active_session


DATABASE_TABLE = "TUSHAR_RETAIL_DB.TUSHAR_RETAIL_SCHEMA.RETAIL_TABLE"

st.set_page_config(
    page_title="Retail Sales Dashboard",
    page_icon="🛍️",
    layout="wide",
)
st.title("Retail Sales Dashboard")
st.caption("Explore sales, customers, products, and fulfillment with shared filters.")

session = get_active_session()

filter_df = session.sql(
    f"""
    SELECT DISTINCT REGION, CATEGORY
    FROM {DATABASE_TABLE}
    WHERE REGION IS NOT NULL OR CATEGORY IS NOT NULL
    ORDER BY REGION, CATEGORY
    """
).to_pandas()

date_df = session.sql(
    f"""
    SELECT MIN(ORDER_DATE) AS MIN_DATE, MAX(ORDER_DATE) AS MAX_DATE
    FROM {DATABASE_TABLE}
    """
).to_pandas()

if filter_df.empty or date_df.empty or pd.isna(date_df.iloc[0]["MIN_DATE"]):
    st.warning("No retail sales data is available in RETAIL_TABLE.")
    st.stop()

regions = sorted(filter_df["REGION"].dropna().astype(str).unique().tolist())
categories = sorted(filter_df["CATEGORY"].dropna().astype(str).unique().tolist())
min_date = pd.to_datetime(date_df.iloc[0]["MIN_DATE"]).date()
max_date = pd.to_datetime(date_df.iloc[0]["MAX_DATE"]).date()


def sql_values(values):
    """Return safely quoted SQL string literals for a filter list."""
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


def query_filter(column, values):
    if not values:
        return "AND 1 = 0"
    return f"AND {column} IN ({sql_values(values)})"


def show_table(dataframe, label, key):
    st.dataframe(dataframe, use_container_width=True, hide_index=True)
    if not dataframe.empty:
        st.download_button(
            f"Download {label} CSV",
            data=dataframe.to_csv(index=False).encode("utf-8"),
            file_name=f"{key}.csv",
            mime="text/csv",
            key=f"download_{key}",
        )


st.sidebar.header("Explore the data")
selected_regions = st.sidebar.multiselect(
    "Region", options=regions, default=regions, key="sales_regions"
)
selected_categories = st.sidebar.multiselect(
    "Category", options=categories, default=categories, key="sales_categories"
)
selected_dates = st.sidebar.date_input(
    "Order date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
    key="sales_date_range",
)

if isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2:
    start_date, end_date = selected_dates
elif selected_dates:
    start_date = end_date = selected_dates
else:
    start_date, end_date = min_date, max_date

where_filters = "\n".join(
    [
        query_filter("REGION", selected_regions),
        query_filter("CATEGORY", selected_categories),
        f"AND ORDER_DATE BETWEEN '{start_date}' AND '{end_date}'",
    ]
)

st.sidebar.caption("All dashboard sections use the same region, category, and date filters.")

summary_df = session.sql(
    f"""
    SELECT
        COALESCE(SUM(SALES), 0) AS TOTAL_SALES,
        COALESCE(SUM(PRICE * QUANTITY * (1 - DISCOUNT)), 0) AS ESTIMATED_REVENUE,
        COUNT(DISTINCT ORDER_ID) AS UNIQUE_ORDERS,
        COUNT(DISTINCT CUSTOMER_ID) AS UNIQUE_CUSTOMERS
    FROM {DATABASE_TABLE}
    WHERE 1 = 1
        {where_filters}
    """
).to_pandas()

summary = summary_df.iloc[0]
sales_total = float(summary["TOTAL_SALES"] or 0)
revenue_total = float(summary["ESTIMATED_REVENUE"] or 0)
order_total = int(summary["UNIQUE_ORDERS"] or 0)
customer_total = int(summary["UNIQUE_CUSTOMERS"] or 0)

metric_columns = st.columns(4)
metric_columns[0].metric("Sales", f"${sales_total:,.2f}")
metric_columns[1].metric("Estimated revenue", f"${revenue_total:,.2f}")
metric_columns[2].metric("Unique orders", f"{order_total:,}")
metric_columns[3].metric("Unique customers", f"{customer_total:,}")

if order_total == 0:
    st.info("No rows match the selected filters. Choose a region, category, or date range with data.")
    st.stop()

market_tab, customer_tab, fulfillment_tab = st.tabs(
    ["Markets and products", "Customers and segments", "Fulfillment"]
)


with market_tab:
    st.subheader("Top cities by sales")
    city_df = session.sql(
        f"""
        SELECT CITY, SUM(SALES) AS TOTAL_SALES
        FROM {DATABASE_TABLE}
        WHERE CITY IS NOT NULL
            {where_filters}
        GROUP BY CITY
        ORDER BY TOTAL_SALES DESC
        LIMIT 10
        """
    ).to_pandas()
    show_table(city_df, "top cities", "top_cities")
    if not city_df.empty:
        city_chart = alt.Chart(city_df).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X("TOTAL_SALES:Q", title="Sales", axis=alt.Axis(format="$,.0f")),
            y=alt.Y("CITY:N", title="City", sort="-x"),
            color=alt.Color("TOTAL_SALES:Q", title="Sales", scale=alt.Scale(scheme="blues")),
            tooltip=[
                alt.Tooltip("CITY:N", title="City"),
                alt.Tooltip("TOTAL_SALES:Q", title="Sales", format="$,.2f"),
            ],
        ).properties(height=360)
        st.altair_chart(city_chart, use_container_width=True)

    st.subheader("Top products by sales")
    product_df = session.sql(
        f"""
        SELECT PRODUCT_ID, CATEGORY, SUB_CATEGORY, SUM(SALES) AS TOTAL_SALES
        FROM {DATABASE_TABLE}
        WHERE PRODUCT_ID IS NOT NULL
            {where_filters}
        GROUP BY PRODUCT_ID, CATEGORY, SUB_CATEGORY
        ORDER BY TOTAL_SALES DESC
        LIMIT 10
        """
    ).to_pandas()
    show_table(product_df, "top products", "top_products")
    if not product_df.empty:
        product_chart = alt.Chart(product_df).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X("TOTAL_SALES:Q", title="Sales", axis=alt.Axis(format="$,.0f")),
            y=alt.Y("PRODUCT_ID:N", title="Product ID", sort="-x"),
            color=alt.Color("CATEGORY:N", title="Category"),
            tooltip=[
                alt.Tooltip("PRODUCT_ID:N", title="Product ID"),
                alt.Tooltip("CATEGORY:N", title="Category"),
                alt.Tooltip("SUB_CATEGORY:N", title="Sub-category"),
                alt.Tooltip("TOTAL_SALES:Q", title="Sales", format="$,.2f"),
            ],
        ).properties(height=360)
        st.altair_chart(product_chart, use_container_width=True)

    st.subheader("Product orders versus sales")
    scatter_df = session.sql(
        f"""
        SELECT
            PRODUCT_ID,
            CATEGORY,
            SUB_CATEGORY,
            COUNT(DISTINCT ORDER_ID) AS ORDER_COUNT,
            SUM(SALES) AS TOTAL_SALES
        FROM {DATABASE_TABLE}
        WHERE PRODUCT_ID IS NOT NULL
            {where_filters}
        GROUP BY PRODUCT_ID, CATEGORY, SUB_CATEGORY
        """
    ).to_pandas()
    show_table(scatter_df, "product order and sales", "product_order_sales")
    if not scatter_df.empty:
        avg_order_count = scatter_df["ORDER_COUNT"].mean()
        avg_total_sales = scatter_df["TOTAL_SALES"].mean()
        points = alt.Chart(scatter_df).mark_circle(size=90, opacity=0.75).encode(
            x=alt.X("ORDER_COUNT:Q", title="Distinct orders"),
            y=alt.Y("TOTAL_SALES:Q", title="Sales", axis=alt.Axis(format="$,.0f")),
            color=alt.Color("CATEGORY:N", title="Category"),
            tooltip=[
                alt.Tooltip("PRODUCT_ID:N", title="Product ID"),
                alt.Tooltip("CATEGORY:N", title="Category"),
                alt.Tooltip("SUB_CATEGORY:N", title="Sub-category"),
                alt.Tooltip("ORDER_COUNT:Q", title="Distinct orders"),
                alt.Tooltip("TOTAL_SALES:Q", title="Sales", format="$,.2f"),
            ],
        )
        vertical = alt.Chart(pd.DataFrame({"x": [avg_order_count]})).mark_rule(
            strokeDash=[5, 5], color="#75869A"
        ).encode(x="x:Q")
        horizontal = alt.Chart(pd.DataFrame({"y": [avg_total_sales]})).mark_rule(
            strokeDash=[5, 5], color="#75869A"
        ).encode(y="y:Q")
        st.altair_chart((points + vertical + horizontal).properties(height=420), use_container_width=True)
        st.caption("Dashed lines show the average order count and sales per product in the filtered results.")


with customer_tab:
    st.subheader("Sales by customer segment and year")
    segment_df = session.sql(
        f"""
        SELECT YEAR(ORDER_DATE) AS ORDER_YEAR, SEGMENT, SUM(SALES) AS TOTAL_SALES
        FROM {DATABASE_TABLE}
        WHERE ORDER_DATE IS NOT NULL AND SEGMENT IS NOT NULL
            {where_filters}
        GROUP BY YEAR(ORDER_DATE), SEGMENT
        ORDER BY ORDER_YEAR, SEGMENT
        """
    ).to_pandas()
    show_table(segment_df, "segment sales by year", "segment_sales_by_year")
    if not segment_df.empty:
        segment_chart = alt.Chart(segment_df).mark_line(point=True).encode(
            x=alt.X("ORDER_YEAR:O", title="Year"),
            y=alt.Y("TOTAL_SALES:Q", title="Sales", axis=alt.Axis(format="$,.0f")),
            color=alt.Color("SEGMENT:N", title="Customer segment"),
            tooltip=[
                alt.Tooltip("ORDER_YEAR:O", title="Year"),
                alt.Tooltip("SEGMENT:N", title="Segment"),
                alt.Tooltip("TOTAL_SALES:Q", title="Sales", format="$,.2f"),
            ],
        ).properties(height=380)
        st.altair_chart(segment_chart, use_container_width=True)

    st.subheader("Average order value by segment")
    order_value_df = session.sql(
        f"""
        SELECT SEGMENT, AVG(ORDER_SALES) AS AVG_ORDER_VALUE
        FROM (
            SELECT ORDER_ID, SEGMENT, SUM(SALES) AS ORDER_SALES
            FROM {DATABASE_TABLE}
            WHERE SEGMENT IS NOT NULL
                {where_filters}
            GROUP BY ORDER_ID, SEGMENT
        ) ORDER_TOTALS
        GROUP BY SEGMENT
        ORDER BY AVG_ORDER_VALUE DESC
        """
    ).to_pandas()
    show_table(order_value_df, "average order value", "average_order_value")
    if not order_value_df.empty:
        order_value_chart = alt.Chart(order_value_df).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X("AVG_ORDER_VALUE:Q", title="Average order value", axis=alt.Axis(format="$,.0f")),
            y=alt.Y("SEGMENT:N", title="Customer segment", sort="-x"),
            color=alt.Color("SEGMENT:N", legend=None),
            tooltip=[
                alt.Tooltip("SEGMENT:N", title="Segment"),
                alt.Tooltip("AVG_ORDER_VALUE:Q", title="Average order value", format="$,.2f"),
            ],
        ).properties(height=300)
        st.altair_chart(order_value_chart, use_container_width=True)

    st.subheader("Repeat customers")
    repeat_df = session.sql(
        f"""
        SELECT COUNT(*) AS REPEAT_CUSTOMERS
        FROM (
            SELECT CUSTOMER_ID
            FROM {DATABASE_TABLE}
            WHERE CUSTOMER_ID IS NOT NULL
                {where_filters}
            GROUP BY CUSTOMER_ID
            HAVING COUNT(DISTINCT ORDER_ID) > 1
        )
        """
    ).to_pandas()
    repeat_customers = int(repeat_df.iloc[0]["REPEAT_CUSTOMERS"] or 0)
    st.metric("Customers with more than one distinct order", f"{repeat_customers:,}")
    st.caption("Repeat activity is measured within the selected date, region, and category filters.")
    show_table(repeat_df, "repeat customer count", "repeat_customers")


with fulfillment_tab:
    st.subheader("Average delivery time by shipping mode")
    delivery_df = session.sql(
        f"""
        SELECT
            SHIP_MODE,
            AVG(DATEDIFF('day', ORDER_DATE, SHIP_DATE)) AS AVG_DELIVERY_DAYS
        FROM {DATABASE_TABLE}
        WHERE SHIP_MODE IS NOT NULL
            AND ORDER_DATE IS NOT NULL
            AND SHIP_DATE IS NOT NULL
            {where_filters}
        GROUP BY SHIP_MODE
        ORDER BY AVG_DELIVERY_DAYS
        """
    ).to_pandas()
    show_table(delivery_df, "delivery time by shipping mode", "delivery_by_ship_mode")
    if not delivery_df.empty:
        delivery_chart = alt.Chart(delivery_df).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X("AVG_DELIVERY_DAYS:Q", title="Average delivery time (days)"),
            y=alt.Y("SHIP_MODE:N", title="Shipping mode", sort="-x"),
            color=alt.value("#0F766E"),
            tooltip=[
                alt.Tooltip("SHIP_MODE:N", title="Shipping mode"),
                alt.Tooltip("AVG_DELIVERY_DAYS:Q", title="Average days", format=".2f"),
            ],
        ).properties(height=340)
        st.altair_chart(delivery_chart, use_container_width=True)
