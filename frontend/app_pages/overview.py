"""Overview dashboard — KPIs and Apache ECharts visualizations."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from api_client import (
    cached_all_students,
    cached_analytics,
    data_version,
    get_api_base,
)
from components import show_backend_offline

st.title("Student registry overview", icon=":material/analytics:", anchor=False)
st.caption("Live cohort metrics computed by FastAPI from SQLite.")

if not st.session_state.get("backend_online"):
    show_backend_offline(st.session_state.get("backend_error") or "Backend is offline.")
    st.stop()

try:
    summary = cached_analytics(get_api_base(), data_version())
    students = cached_all_students(get_api_base(), data_version())
except Exception as exc:
    show_backend_offline(str(exc))
    st.stop()

total = int(summary["total_students"])
if total == 0:
    st.info(
        "No student records found. Go to **Student roster** or **Bulk tools & logs** to add students.",
        icon=":material/info:",
    )
    st.stop()

top = summary.get("top_scorer")
pass_rate = float(summary["pass_rate"])
avg_marks = float(summary["avg_marks"])
median_marks = float(summary["median_marks"])
avg_age = float(summary["avg_age"])

# KPI row — equal-height bordered cards with clear non-color-only context.
with st.grid(4, gap="medium"):
    st.metric(
        "Total students",
        f"{total}",
        f"{summary['total_courses']} active courses",
        delta_color="off",
        border=True,
        height="stretch",
    )
    st.metric(
        "Average marks",
        f"{avg_marks:.1f}",
        f"Median {median_marks:.1f}",
        delta_color="off",
        border=True,
        height="stretch",
    )
    st.metric(
        "Pass rate (60+)",
        f"{pass_rate:.1f}%",
        f"{summary['pass_count']} of {total} passing",
        delta_color="off",
        border=True,
        height="stretch",
    )
    st.metric(
        "Top score",
        f"{top['marks']}/100" if top else "—",
        f"{top['name']} · {top['course']}" if top else f"Avg age {avg_age:.1f}",
        delta_color="off",
        border=True,
        height="stretch",
    )

col_left, col_right = st.columns(2, gap="medium")

courses_df = pd.DataFrame(summary["courses"])
with col_left:
    with st.container(border=True, height="stretch"):
        st.subheader("Average marks by course", anchor=False)
        st.caption(f"Dashed line marks the cohort average ({avg_marks:.1f}).")
        chart_df = courses_df.sort_values("avg_marks", ascending=True)[
            ["course", "avg_marks", "student_count", "pass_rate"]
        ]
        st.echarts_chart(
            {
                "tooltip": {
                    "trigger": "axis",
                    "axisPointer": {"type": "shadow"},
                },
                "grid": {"left": 16, "right": 32, "top": 18, "bottom": 24, "containLabel": True},
                "dataset": {"source": chart_df},
                "xAxis": {"type": "value", "min": 0, "max": 100, "name": "Marks"},
                "yAxis": {"type": "category"},
                "series": [
                    {
                        "type": "bar",
                        "name": "Avg marks",
                        "encode": {
                            "x": "avg_marks",
                            "y": "course",
                            "tooltip": ["avg_marks", "student_count", "pass_rate"],
                        },
                        "label": {"show": True, "position": "right", "formatter": "{@avg_marks}"},
                        "markLine": {
                            "symbol": "none",
                            "lineStyle": {"type": "dashed"},
                            "label": {"formatter": f"Avg {avg_marks:.1f}", "position": "insideEndTop"},
                            "data": [{"xAxis": avg_marks}],
                        },
                    }
                ],
            },
            height=max(240, 48 * len(chart_df)),
            alt=(
                f"Course average marks ranging from {chart_df['avg_marks'].min():.1f} "
                f"to {chart_df['avg_marks'].max():.1f}, compared to cohort average {avg_marks:.1f}"
            ),
        )

grades_df = pd.DataFrame(summary["grade_distribution"])
with col_right:
    with st.container(border=True, height="stretch"):
        st.subheader("Grade distribution", anchor=False)
        st.caption("Number of students per grade band (A+ = 90+, A = 80+, B = 70+, C = 60+, F < 60).")
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                "grid": {"left": 16, "right": 20, "top": 24, "bottom": 24, "containLabel": True},
                "dataset": {"source": grades_df},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "minInterval": 1, "name": "Students"},
                "series": [
                    {
                        "type": "bar",
                        "name": "Students",
                        "encode": {
                            "x": "grade",
                            "y": "count",
                            "tooltip": ["count", "percentage"],
                        },
                        "label": {"show": True, "position": "top", "formatter": "{@count}"},
                    }
                ],
            },
            height=max(240, 48 * len(chart_df)),
            alt="Student counts across letter grade bands from A+ to F",
        )

# Age vs marks scatter + Top performers table
sc_col, top_col = st.columns([1.4, 1], gap="medium")

students_df = pd.DataFrame(students)
with sc_col:
    with st.container(border=True, height="stretch"):
        st.subheader("Age vs marks by course", anchor=False)
        st.caption("Dashed horizontal line marks the passing threshold (60).")
        course_names = sorted(students_df["course"].unique().tolist())
        datasets = [{"source": students_df[["name", "id", "course", "age", "marks", "grade"]]}]
        for course_name in course_names:
            datasets.append(
                {
                    "transform": {
                        "type": "filter",
                        "config": {"dimension": "course", "=": course_name},
                    }
                }
            )
        series = []
        for idx, course_name in enumerate(course_names, start=1):
            s_item: dict = {
                "type": "scatter",
                "name": course_name,
                "datasetIndex": idx,
                "symbolSize": 13,
                "encode": {
                    "x": "age",
                    "y": "marks",
                    "tooltip": ["name", "id", "course", "age", "marks", "grade"],
                },
            }
            if idx == 1:
                s_item["markLine"] = {
                    "symbol": "none",
                    "lineStyle": {"type": "dashed"},
                    "label": {"formatter": "Pass (60)", "position": "insideEndTop"},
                    "data": [{"yAxis": 60}],
                }
            series.append(s_item)

        st.echarts_chart(
            {
                "legend": {"top": 0},
                "tooltip": {"trigger": "item"},
                "grid": {"left": 20, "right": 24, "top": 44, "bottom": 28, "containLabel": True},
                "dataset": datasets,
                "xAxis": {"type": "value", "name": "Age", "scale": True},
                "yAxis": {"type": "value", "name": "Marks", "min": 0, "max": 100},
                "series": series,
            },
            height=320,
            alt="Scatter plot comparing student age and marks grouped by course relative to the 60-mark pass line",
        )

with top_col:
    with st.container(border=True, height="stretch"):
        st.subheader("Top performers", anchor=False)
        st.caption("Highest-scoring students across all enrolled courses.")
        top_df = students_df.sort_values(["marks", "name"], ascending=[False, True]).head(6)[
            ["id", "name", "course", "marks", "grade"]
        ]
        st.dataframe(
            top_df,
            hide_index=True,
            width="stretch",
            height=290,
            column_config={
                "id": st.column_config.TextColumn("ID", width="small"),
                "name": st.column_config.TextColumn("Name"),
                "course": st.column_config.TextColumn("Course"),
                "marks": st.column_config.ProgressColumn(
                    "Marks", min_value=0, max_value=100, format="%d"
                ),
                "grade": st.column_config.TextColumn("Grade", width="small"),
            },
            alt="Top six highest-scoring students across all courses",
        )
