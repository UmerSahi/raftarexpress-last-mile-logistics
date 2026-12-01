"""RaftarExpress Operational Analytics Dashboard (Streamlit)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
_ROOT_DIR = str(Path(__file__).resolve().parents[1])
if _SCRIPT_DIR in sys.path:
    sys.path.remove(_SCRIPT_DIR)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from app.analytics.data_loader import load_logistics_data  # noqa: E402
from app.core.config import get_settings  # noqa: E402

st.set_page_config(
    page_title="RaftarExpress Operations Control",
    layout="wide",
)

settings = get_settings()


@st.cache_data(ttl=300)
def load_dashboard_data():
    data = load_logistics_data()
    orders = data["orders"]
    deliveries = data["deliveries"]
    hubs = data["hubs"]
    riders = data["riders"]
    df = orders.merge(deliveries, on="order_id", suffixes=("", "_dlv"))
    df = df.merge(hubs[["hub_id", "area_name", "hub_name"]], on="hub_id", how="left")
    return df, hubs, riders


st.title("RaftarExpress — Lahore Last-Mile Operations Dashboard")
st.caption("Enterprise geospatial & operational analytics powered by generated logistics data.")

try:
    df, hubs, riders = load_dashboard_data()
except Exception as exc:
    st.error(f"Dataset not available: {exc}. Run `python -m scripts.generate_data` first.")
    st.stop()

# Sidebar Filters
st.sidebar.header("Operational Filters")
min_date = df["order_timestamp"].dt.date.min()
max_date = df["order_timestamp"].dt.date.max()
date_range = st.sidebar.date_input("Date Range", value=(min_date, max_date), min_value=min_date, max_value=max_date)
areas = sorted(df["area_name"].dropna().unique().tolist())
selected_areas = st.sidebar.multiselect("Area", options=areas, default=areas)
statuses = sorted(df["delivery_status"].dropna().unique().tolist())
selected_statuses = st.sidebar.multiselect("Delivery Status", options=statuses, default=statuses)
pay_methods = sorted(df["payment_method"].dropna().unique().tolist())
selected_pay = st.sidebar.multiselect("Payment Method", options=pay_methods, default=pay_methods)
hour_range = st.sidebar.slider("Hour of Day (PKT)", 0, 23, (0, 23))
h3_res_choice = st.sidebar.selectbox("H3 Resolution", [8, 7, 9], index=0)

if isinstance(date_range, tuple) and len(date_range) == 2:
    d_start, d_end = date_range
else:
    d_start = d_end = date_range

mask = (
    (df["order_timestamp"].dt.date >= d_start)
    & (df["order_timestamp"].dt.date <= d_end)
    & (df["area_name"].isin(selected_areas))
    & (df["delivery_status"].isin(selected_statuses))
    & (df["payment_method"].isin(selected_pay))
    & (df["order_timestamp"].dt.hour >= hour_range[0])
    & (df["order_timestamp"].dt.hour <= hour_range[1])
)
filtered = df[mask]

section = st.sidebar.radio(
    "Dashboard Section",
    [
        "1. Executive Overview",
        "2. Order Distribution",
        "3. Geospatial Heatmaps",
        "4. Routing Analysis",
        "5. Address Intelligence",
        "6. Delivery Performance",
        "7. COD Refusal Analysis",
        "8. Rider Utilisation",
        "9. Supply and Demand",
        "10. Data Quality",
    ],
)

if section == "1. Executive Overview":
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Filtered Orders", f"{len(filtered):,}")
    c2.metric("Active Fleet", f"{len(riders):,} riders")
    avg_dur = filtered["actual_duration_min"].mean()
    c3.metric("Mean Delivery Time", f"{avg_dur:.1f} min" if pd.notna(avg_dur) else "N/A")
    cod_sub = filtered[filtered["payment_method"] == "COD"]
    ref_rate = 100.0 * cod_sub["cod_refused"].mean() if not cod_sub.empty else 0.0
    c4.metric("COD Refusal Rate", f"{ref_rate:.2f}%")

    daily = (
        filtered.assign(date=filtered["order_timestamp"].dt.date)
        .groupby("date", as_index=False)["order_id"]
        .count()
        .rename(columns={"order_id": "orders"})
    )
    fig = px.line(daily, x="date", y="orders", title="Daily Order Volume")
    st.plotly_chart(fig, use_container_width=True)

elif section == "2. Order Distribution":
    by_area = filtered.groupby("area_name", as_index=False)["order_id"].count().sort_values("order_id", ascending=False)
    fig = px.bar(by_area, x="area_name", y="order_id", title="Orders by Lahore Area", labels={"order_id": "Orders"})
    st.plotly_chart(fig, use_container_width=True)

    hourly = (
        filtered.assign(hour=filtered["order_timestamp"].dt.hour)
        .groupby("hour", as_index=False)["order_id"]
        .count()
        .rename(columns={"order_id": "orders"})
    )
    st.plotly_chart(px.bar(hourly, x="hour", y="orders", title="Hourly Order Distribution (PKT)"), use_container_width=True)

elif section == "3. Geospatial Heatmaps":
    st.subheader(f"H3 Spatial Heatmaps (Active Selection: Resolution {h3_res_choice})")
    map_files = {
        "Order Density": settings.reports_dir / "maps" / "h3_order_density.html",
        "Rider Distribution": settings.reports_dir / "maps" / "h3_rider_distribution.html",
        "Delivery Failure Density": settings.reports_dir / "maps" / "h3_failure_density.html",
        "COD Refusal Density": settings.reports_dir / "maps" / "h3_cod_refusal_density.html",
        "Delivery Duration": settings.reports_dir / "maps" / "h3_delivery_duration.html",
        "Supply vs Demand": settings.reports_dir / "maps" / "h3_supply_demand.html",
    }
    choice = st.selectbox("Select Heatmap Layer", list(map_files.keys()))
    if map_files[choice].exists():
        st.components.v1.html(map_files[choice].read_text(encoding="utf-8"), height=560)
    else:
        st.warning("Map HTML not generated yet. Run `python -m scripts.run_eda`.")

elif section == "4. Routing Analysis":
    summary_path = settings.reports_dir / "metrics" / "straight_vs_road_summary.json"
    if summary_path.exists():
        st.json(json.loads(summary_path.read_text(encoding="utf-8")))
    else:
        st.info("Run `python -m scripts.build_network` to generate straight-line vs road-distance metrics.")

elif section == "5. Address Intelligence":
    eval_path = settings.reports_dir / "address_evaluation" / "address_evaluation_metrics.json"
    if eval_path.exists():
        metrics = json.loads(eval_path.read_text(encoding="utf-8"))
        c1, c2, c3 = st.columns(3)
        c1.metric("Geocoded (%)", f"{metrics['successful_geocoding_pct']}%")
        c2.metric("Within 100m (%)", f"{metrics['within_100m_accuracy_pct']}%")
        c3.metric("Median Error", f"{metrics['median_positional_error_m']} m")
        st.dataframe(pd.DataFrame(metrics["by_category"]), use_container_width=True)
    else:
        st.info("Run `python -m scripts.run_address_evaluation` first.")

elif section == "6. Delivery Performance":
    perf = (
        filtered.groupby("area_name", as_index=False)
        .agg(
            orders=("order_id", "count"),
            mean_min=("actual_duration_min", "mean"),
            p90_min=("actual_duration_min", lambda s: s.quantile(0.90)),
        )
        .round(2)
    )
    st.dataframe(perf, use_container_width=True)

elif section == "7. COD Refusal Analysis":
    cod_df = filtered[filtered["payment_method"] == "COD"]
    seg = cod_df.groupby("customer_segment", as_index=False)["cod_refused"].mean()
    seg["refusal_pct"] = (seg["cod_refused"] * 100).round(2)
    st.plotly_chart(px.bar(seg, x="customer_segment", y="refusal_pct", title="COD Refusal Rate by Segment (%)"), use_container_width=True)

elif section == "8. Rider Utilisation":
    st.plotly_chart(px.histogram(riders, x="historical_utilisation", nbins=25, title="Rider Baseline Utilisation"), use_container_width=True)

elif section == "9. Supply and Demand":
    h3_csv = settings.reports_dir / "metrics" / "h3_cell_metrics.csv"
    if h3_csv.exists():
        h3_df = pd.read_csv(h3_csv)
        st.dataframe(h3_df.sort_values("supply_demand_ratio").head(25), use_container_width=True)

elif section == "10. Data Quality":
    st.write("Null Counts in Filtered Dataset")
    st.dataframe(filtered.isna().sum().rename("null_count").to_frame(), use_container_width=True)
