"""Gate 2: the 12 answers (SQL + pandas cross-check) and unit economics.

Usage: python solve_gate2.py --data <raw folder> --out <folder holding orders_clean.csv>
"""
import argparse, json, sqlite3
from pathlib import Path
import pandas as pd

VIEWS = """
CREATE VIEW since AS SELECT * FROM orders WHERE since_launch = 1;

-- every night-enabled store x every night since launch, orders or not
CREATE VIEW store_nights AS
WITH RECURSIVE n(night) AS (
  SELECT '2026-09-28'
  UNION ALL SELECT date(night, '+1 day') FROM n
  WHERE night < (SELECT date(MAX(ist)) FROM orders))
SELECT s.store_id, s.city, n.night FROM stores s CROSS JOIN n WHERE s.night_enabled = 1;

-- order-level contribution BEFORE night store cost
CREATE VIEW econ AS
SELECT o.*, {m} * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
       r.rider_cost_per_order AS rider, {p} AS packaging
FROM since o JOIN rider_cost r ON r.hour = o.hour_ist;
"""

Q = {
1: ("Delivered orders after cleaning (16 weeks)",
"SELECT COUNT(*) FROM orders"),
2: ("Net GMV by city since launch, ranked",
"""SELECT city, ROUND(SUM(gmv - refund_amount), 2) AS net_gmv
FROM since GROUP BY city ORDER BY net_gmv DESC"""),
3: ("Night share of orders since launch (%)",
"SELECT ROUND(100.0 * AVG(is_night), 2) FROM since"),
4: ("AOV since launch, night vs day",
"""SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS part, ROUND(AVG(gmv), 2) AS aov
FROM since GROUP BY is_night ORDER BY is_night DESC"""),
5: ("On-time % since launch, night vs day",
"""SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS part,
       ROUND(100.0 * AVG(delivered_minutes <= promised_minutes), 2) AS on_time_pct
FROM since GROUP BY is_night ORDER BY is_night DESC"""),
6: ("Contribution margin per order, night vs day",
"""SELECT 'night' AS part, ROUND((SUM(net_revenue - rider - packaging)
       - (SELECT COUNT(*) * {s} FROM store_nights)) / COUNT(*), 2) AS cm_per_order
FROM econ WHERE is_night = 1
UNION ALL
SELECT 'day', ROUND(AVG(net_revenue - rider - packaging), 2) FROM econ WHERE is_night = 0"""),
7: ("Night contribution margin per order by city (worst first)",
"""SELECT e.city, ROUND((SUM(net_revenue - rider - packaging)
       - (SELECT COUNT(*) * {s} FROM store_nights n WHERE n.city = e.city)) / COUNT(*), 2) AS cm_per_order
FROM econ e WHERE is_night = 1 GROUP BY e.city ORDER BY cm_per_order"""),
8: ("Night repeat rate (%)",
"""WITH c AS (SELECT customer_id, COUNT(*) AS n FROM since WHERE is_night = 1 GROUP BY customer_id)
SELECT ROUND(100.0 * AVG(n >= 2), 2) FROM c"""),
9: ("Refund rate (refunded GMV / GMV), night vs day (%)",
"""SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS part,
       ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_pct
FROM since GROUP BY is_night ORDER BY is_night DESC"""),
10: ("Duplicate order rows removed",
"SELECT COUNT(*) - COUNT(DISTINCT order_id || '|' || status) FROM raw_orders"),
11: ("Raw rows stamped in UTC",
"SELECT COUNT(*) FROM raw_orders WHERE created_at LIKE '%Z'"),
12: ("Night orders per ASSIGNED user since launch, and lift",
"""WITH per_user AS (
  SELECT a.experiment_group AS grp, a.customer_id, COUNT(o.order_id) AS n
  FROM assignment a
  LEFT JOIN since o ON o.customer_id = a.customer_id AND o.is_night = 1
  GROUP BY a.experiment_group, a.customer_id),
g AS (SELECT grp, COUNT(*) AS users, SUM(n) AS night_orders, 1.0 * SUM(n) / COUNT(*) AS rate
      FROM per_user GROUP BY grp)
SELECT grp, users, night_orders, ROUND(rate, 4) AS per_user,
       ROUND(100.0 * (rate / (SELECT rate FROM g WHERE grp = 'control') - 1), 2) AS lift_pct
FROM g ORDER BY grp DESC"""),
}

def main(data: Path, out: Path):
    cost = json.loads((data / "cost_sheet.json").read_text())
    M, P, S = (cost["gross_margin_on_goods"], cost["packaging_cost_per_order"],
               cost["night_store_cost_per_store_per_night_inr"])
    o = pd.read_csv(out / "orders_clean.csv")
    raw = pd.read_csv(data / "orders.csv")
    asg = pd.read_csv(data / "experiment_assignment.csv")
    stores = pd.read_csv(data / "stores.csv")
    rider = pd.read_csv(data / "cost_rider_by_hour.csv")

    db = sqlite3.connect(":memory:")
    for name, df in [("orders", o), ("raw_orders", raw), ("assignment", asg),
                     ("stores", stores), ("rider_cost", rider)]:
        df.to_sql(name, db, index=False)
    db.execute("CREATE INDEX i1 ON orders(customer_id)")
    db.executescript(VIEWS.format(m=M, p=P))
    sql = {k: v[1].replace("{s}", str(S)) for k, v in Q.items()}
    res = {k: pd.read_sql(q, db) for k, q in sql.items()}

    # ---------- independent pandas version ----------
    s = o[o.since_launch].copy()
    s["part"] = s.is_night.map({True: "night", False: "day"})
    s["rider"] = s.hour_ist.map(rider.set_index("hour").rider_cost_per_order)
    s["net_revenue"] = M * (s.gmv - s.discount) + s.delivery_fee
    s["pre_store"] = s.net_revenue - s.rider - P
    nights = (pd.to_datetime(o.ist).max().normalize() - pd.Timestamp("2026-09-28")).days + 1
    ns = stores[stores.night_enabled]
    city_cost = ns.groupby("city").size() * nights * S
    n = s[s.is_night]
    per = n.groupby("customer_id").size()
    u = asg.assign(n=asg.customer_id.map(per).fillna(0)).groupby("experiment_group").n.agg(["size", "sum", "mean"])
    g = s.groupby("part")
    py = {
        1: [len(o)],
        2: (s.gmv - s.refund_amount).groupby(s.city).sum().sort_values(ascending=False).tolist(),
        3: [100 * s.is_night.mean()],
        4: [g.gmv.mean()["night"], g.gmv.mean()["day"]],
        5: [100 * g.on_time.mean()["night"], 100 * g.on_time.mean()["day"]],
        6: [(n.pre_store.sum() - city_cost.sum()) / len(n), s[~s.is_night].pre_store.mean()],
        7: ((n.groupby("city").pre_store.sum() - city_cost) / n.groupby("city").size()).sort_values().tolist(),
        8: [100 * (per >= 2).mean()],
        9: [100 * g.refund_amount.sum()[p] / g.gmv.sum()[p] for p in ("night", "day")],
        10: [len(raw) - len(raw.drop_duplicates(["order_id", "status"]))],
        11: [raw.created_at.str.endswith("Z").sum()],
        12: [u.loc["free_delivery", "mean"], u.loc["control", "mean"]],
    }
    col = {2: "net_gmv", 4: "aov", 5: "on_time_pct", 6: "cm_per_order", 7: "cm_per_order",
           9: "refund_pct", 12: "per_user"}
    for k, v in py.items():
        got = res[k][col[k]] if k in col else res[k].iloc[:, 0]
        assert len(got) == len(v) and all(abs(a - b) <= 0.0051 for a, b in zip(got, v)), (k, list(got), v)

    rows = []
    for k, df in res.items():
        ans = str(df.iloc[0, 0]) if df.size == 1 else "; ".join(
            " | ".join(f"{c}={x}" for c, x in zip(df.columns, r)) for r in df.itertuples(index=False))
        rows.append(dict(q=k, question=Q[k][0], answer=ans, sql=sql[k]))
    pd.DataFrame(rows).to_csv(out / "answers_12.csv", index=False)

    # ---------- unit economics (since launch) ----------
    s["hour_band"] = pd.cut(s.hour_ist, [-1, 3, 5, 11, 16, 21, 23],
                            labels=["00-04 night", "04-06", "06-12", "12-17", "17-22", "22-24"]).astype(str)
    total_store = city_cost.sum()
    def table(dims, section):
        out_rows = []
        for key, d in s.groupby(dims, sort=True):
            key = key if isinstance(key, tuple) else (key,)
            night = d[d.is_night]
            if dims == ["city"] or "city" in dims:
                store = city_cost[d.city.iloc[0]] if len(night) else 0
            else:
                store = total_store if len(night) else 0
            cm = d.pre_store.sum() - store
            k = len(d)
            out_rows.append(dict(section=section, segment=" / ".join(map(str, key)), orders=k,
                gmv=d.gmv.sum(), goods_margin=M * (d.gmv - d.discount).sum(),
                delivery_fee=d.delivery_fee.sum(), net_revenue=d.net_revenue.sum(),
                rider=d.rider.sum(), packaging=P * k, night_store=store, cm=cm,
                cm_per_order=cm / k, refunds=d.refund_amount.sum(),
                cm_after_refunds_per_order=(cm - d.refund_amount.sum()) / k,
                cm_after_margin_only_refunds_per_order=(cm - M * d.refund_amount.sum()) / k))
        return pd.DataFrame(out_rows)
    ue = pd.concat([table(["part"], "day_night"), table(["hour_band"], "hour_band"),
                    table(["city"], "city_all"), table(["city", "part"], "city_day_night")])
    ue.round(2).to_csv(out / "unit_economics.csv", index=False)

    sn = pd.read_sql("""SELECT n.city, COUNT(*) AS store_nights, SUM(c.k IS NULL) AS zero_order,
        MIN(COALESCE(c.k,0)) AS min_orders FROM store_nights n LEFT JOIN
        (SELECT store_id, date(ist) night, COUNT(*) k FROM since WHERE is_night=1 GROUP BY 1,2) c
        USING (store_id, night) GROUP BY n.city""", db)

    print("SQL and pandas agree on all 12.\n")
    for r in rows: print(f"Q{r['q']}: {r['answer']}")
    print("\n" + ue.round(2).to_string(index=False))
    print("\n" + sn.to_string(index=False))

if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--data", type=Path, default=Path("."))
    a.add_argument("--out", type=Path, default=Path("outputs"))
    x = a.parse_args()
    main(x.data, x.out)
