import re
from pathlib import Path
import duckdb, pandas as pd, streamlit as st

st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")
CITIES = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]
BANDS = ["00-04 night", "04-06", "06-12", "12-17", "17-22", "22-24"]
GROUPS = ["free_delivery", "control"]
METRICS = {"orders": "Orders", "gmv": "GMV (₹)", "aov": "AOV (₹)", "margin_per_order": "Margin per order (₹)",
           "repeat_rate": "Repeat rate (%)", "on_time_pct": "On-time (%)"}

@st.cache_resource
def database():
    con = duckdb.connect()
    df = pd.read_parquet(Path(__file__).parent / "dashboard_data.parquet")
    con.register("src", df)
    con.execute("CREATE TABLE sales AS SELECT * FROM src")
    con.unregister("src")
    con.execute("SET enable_external_access=false")   # no file or network access from queries
    return con

def run(sql):
    return database().cursor().execute(sql).df()

def build_sql(where, dim=None):
    d = f"{dim}, " if dim else ""
    g = f"GROUP BY {dim}" if dim else ""
    join = f"JOIN r USING ({dim})" if dim else "CROSS JOIN r"
    return f"""WITH f AS (SELECT * FROM sales WHERE {where}),
a AS (SELECT {d}SUM(orders) AS orders, SUM(gmv) AS gmv, SUM(gmv)/SUM(orders) AS aov,
      SUM(margin)/SUM(orders) AS margin_per_order, 100.0*SUM(on_time)/SUM(orders) AS on_time_pct
      FROM f {g}),
c AS (SELECT {d}cust, SUM(orders) AS n FROM f GROUP BY {d}cust),
r AS (SELECT {d}100.0*AVG(CASE WHEN n>=2 THEN 1 ELSE 0 END) AS repeat_rate FROM c {g})
SELECT * FROM a {join}""" + (f" ORDER BY {dim}" if dim else "")

def inlist(col, values):
    return f"{col} IN (" + ",".join(f"'{v}'" for v in values) + ")"

def ask(q):
    """Small rule-based translator. Refuses words it does not understand instead of ignoring them."""
    t = q.lower().replace("on-time", "ontime").replace("on time", "ontime").replace("free delivery", "free")
    dims = {"city": "city", "cities": "city", "week": "week", "weekly": "week", "band": "hour_band",
            "group": "experiment_group", "store": "store_id", "daypart": "daypart"}
    group = re.search(r"(?:by|per|each) (city|week|band|hour band|group|store|daypart)", t)
    dim = dims[group[1].split()[-1]] if group else ("week" if "weekly" in t else None)
    where = []
    cities = [c for c in CITIES if c.lower() in t]
    if cities:
        where.append(inlist("city", cities))
        if len(cities) > 1: dim = dim or "city"
    night, day = re.search(r"\bnight\b", t), re.search(r"\bday\b", t)
    if night and day: dim = dim or "daypart"
    elif night or day: where.append(f"daypart='{'night' if night else 'day'}'")
    free, ctrl = re.search(r"\bfree\b", t), re.search(r"\bcontrol\b", t)
    if free and ctrl: dim = dim or "experiment_group"
    elif free or ctrl: where.append(f"experiment_group='{'free_delivery' if free else 'control'}'")
    weeks = re.search(r"weeks? (\d+)(?:\s*(?:-|to)\s*(\d+))?", t)
    if weeks: where.append(f"week BETWEEN {int(weeks[1])} AND {int(weeks[2] or weeks[1])}")
    if "since launch" in t or "after launch" in t: where.append("week>=9")
    if "before launch" in t: where.append("week<=8")

    known = set("what whats is are was the a of for in by per each show me give and vs versus compare between "
                "how many much order orders gmv sales aov average value margin contribution profit repeat rate "
                "ontime percentage percent night day daypart city cities week weeks weekly hour band group store "
                "at with from on free control delivery users experiment since after before launch to".split())
    known |= {c.lower() for c in CITIES}
    unknown = [w for w in re.findall(r"[a-z]+", t) if w not in known]
    found = [k for k, pat in {"orders": r"how many|\borders\b", "gmv": r"gmv|sales", "aov": r"aov|average (order )?value",
             "margin_per_order": r"margin|profit", "repeat_rate": "repeat", "on_time_pct": "ontime"}.items()
             if re.search(pat, t)]
    if len(found) > 1 and "orders" in found and "how many" not in t: found.remove("orders")
    if re.search(r"(before|after|since) weeks?\b|weeks? \d+\s*(and|,|&)", t): return None, []
    if unknown or not found: return None, unknown
    cols = ([dim] if dim else []) + found
    sql = f"SELECT {', '.join(cols)} FROM (\n{build_sql(' AND '.join(where) or 'TRUE', dim)}\n)"
    return sql + (f" ORDER BY {dim}" if dim else ""), []

st.title("Zippto Night Owl")
dash, chat = st.tabs(["Dashboard", "Ask the data"])

with st.sidebar:
    st.header("Filters")
    city = st.multiselect("City", CITIES, CITIES)
    band = st.multiselect("Hour band (IST)", BANDS, BANDS)
    week = st.slider("Week (launch is week 9)", 1, 16, (9, 16))
    group = st.multiselect("Experiment group", GROUPS, GROUPS)

with dash:
    if not (city and band and group):
        st.info("Pick at least one city, hour band and experiment group.")
    else:
        where = " AND ".join([inlist("city", city), inlist("hour_band", band), inlist("experiment_group", group),
                              f"week BETWEEN {week[0]} AND {week[1]}"])
        total = run(build_sql(where)).iloc[0]
        if pd.isna(total.orders):
            st.info("No orders match these filters. Night orders start in week 9.")
        else:
            for col, (k, label) in zip(st.columns(6), METRICS.items()):
                col.metric(label, f"{total[k]:,.0f}" if k in ("orders", "gmv") else f"{total[k]:,.2f}")
            trend = run(build_sql(where, "week")).set_index("week")
            m = st.selectbox("Weekly trend", list(METRICS), 3, format_func=METRICS.get)
            st.line_chart(trend[m])
            st.subheader("Drill down")
            dim = st.radio("Break down by", ["city", "hour_band", "daypart", "experiment_group", "week"], horizontal=True)
            st.dataframe(run(build_sql(where, dim)).rename(columns=METRICS).round(2), hide_index=True)
            one = st.selectbox("Stores in a city", city)
            st.dataframe(run(build_sql(f"{where} AND city='{one}'", "store_id")).rename(columns=METRICS).round(2), hide_index=True)
    st.caption("Delivered, cleaned orders. Margin is after rider and packaging cost; night store cost is shared "
               "across each city-week's night orders. Refunds are not deducted. Repeat rate: customers with 2+ "
               "orders within the current selection. Sidebar filters apply to this tab only.")

with chat:
    st.write("Try: *night margin by city since launch*, *repeat rate at night since launch*, "
             "*orders free vs control week 16*, *AOV night vs day since launch*.")
    q = st.text_input("Your question")
    if q:
        sql, unknown = ask(q)
        if sql:
            st.dataframe(run(sql).round(2), hide_index=True)
            if not re.search("launch|week", q.lower()): st.caption("No period given, so this covers all 16 weeks.")
            with st.expander("SQL used"): st.code(sql, language="sql")
        else:
            st.warning("I can't answer that reliably." + (f" Words I don't know: {', '.join(unknown)}." if unknown else "")
                       + " Ask about orders, GMV, AOV, margin, repeat rate or on-time %.")
