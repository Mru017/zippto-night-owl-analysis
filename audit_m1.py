"""Read-only M1 diagnostics. Changes nothing.  Usage: python audit_m1.py [data_folder]"""
import sys, re
from pathlib import Path
import pandas as pd

D = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
load = lambda f: pd.read_csv(D / f)
o, cu, st, ri, ex = map(load, ["orders.csv", "customers.csv", "stores.csv",
                               "riders.csv", "experiment_assignment.csv"])
show = ["order_id", "customer_id", "city", "created_at", "source_system", "status", "gmv"]
head = lambda t: print(f"\n{'='*70}\n{t}\n{'='*70}")

head("1. DUPLICATES")
print("raw rows:", len(o))
print("exact extra rows:", o.duplicated().sum())
print("repeated order_id extra rows:", o.order_id.duplicated().sum())
u = o.drop_duplicates()
near = u[u.order_id.duplicated(keep=False)]
print("near-duplicate extra rows (same id, not identical):", u.order_id.duplicated().sum())
for c in o.columns.drop("order_id"):
    k = (near.groupby("order_id")[c].nunique(dropna=False) > 1).sum()
    if k: print(f"  ids where {c} differs: {k}")
for i in near.order_id.drop_duplicates().head(3):
    print(near[near.order_id == i][show].to_string(index=False), "\n")

head("2. TIMESTAMPS")
shape = o.created_at.str.replace(r"\d", "9", regex=True)
print(pd.crosstab(shape, o.source_system))
z = o.created_at.str.endswith("Z")
print("EXACT UTC rows (raw):", z.sum(), "| after exact de-dup:", u.created_at.str.endswith("Z").sum())
print(o[z][show].head(2).to_string(index=False)); print(o[~z][show].head(2).to_string(index=False))

head("3. CITY VALUES (repr shows trailing spaces)")
for name, s in [("orders", o.city), ("stores", st.city), ("customers", cu.city), ("riders", ri.city)]:
    print(name, {repr(k): int(v) for k, v in s.value_counts().items()})

head("4. REFUNDS")
neg, ref = o.gmv < 0, o.status == "REFUNDED"
print("negative gmv:", neg.sum(), "| REFUNDED:", ref.sum(), "| mismatches:", (neg != ref).sum())
print("REFUNDED ids ending -R:", o[ref].order_id.str.endswith("-R").sum())
r = u[u.status == "REFUNDED"].drop_duplicates("order_id")
par = u[u.status != "REFUNDED"].drop_duplicates("order_id")
m = r.assign(pid=r.order_id.str.removesuffix("-R")).merge(par, left_on="pid", right_on="order_id",
                                                          how="left", suffixes=("_ref", ""))
print("unique refunds:", len(r), "| parent missing:", m.order_id.isna().sum(),
      "| parent status:", m.status.value_counts().to_dict(),
      "| refund bigger than order:", (-m.gmv_ref > m.gmv + 0.01).sum())
for i in m.pid.head(3):
    print(u[u.order_id.isin([i, i + "-R"])].drop_duplicates("order_id")[show].to_string(index=False), "\n")

head("5. TEST ORDERS")
pat = re.compile(r"test|qa|dummy|demo", re.I)
for name, df in [("orders", o), ("customers", cu), ("stores", st), ("riders", ri), ("assignment", ex)]:
    for c in df.columns:
        v = df[c].astype("string")
        hit = v.str.contains(pat, na=False)
        if hit.any(): print(f"{name}.{c}: {hit.sum()} rows, values {v[hit].unique()[:5].tolist()}")
print("promo_code:", o.promo_code.value_counts(dropna=False).to_dict())
print("gmv == 0:", (o.gmv == 0).sum(), "| 0 < gmv <= 1:", o.gmv.between(0.001, 1).sum())
t = o.is_test
print("is_test=True:", t.sum(), "| customers:", o[t].customer_id.unique().tolist(),
      "| gmv:", o[t].gmv.unique().tolist())

head("6. STATUS (raw rows)")
print(o.status.value_counts(dropna=False).to_string())

head("7. NULLS / DURATIONS / ORPHANS")
for name, df in [("orders", o), ("customers", cu), ("stores", st), ("riders", ri), ("assignment", ex)]:
    print(name, "nulls:", df.isna().sum()[lambda s: s > 0].to_dict())
print("delivered_minutes null by status:", o[o.delivered_minutes.isna()].status.value_counts().to_dict())
print("negative minutes:", (o.delivered_minutes < 0).sum(), "| zero:", (o.delivered_minutes == 0).sum(),
      "| min/max:", o.delivered_minutes.min(), o.delivered_minutes.max())
print("negative discount:", (o.discount < 0).sum(), "| negative fee:", (o.delivery_fee < 0).sum())
for col, dim, name in [("customer_id", cu, "customers"), ("store_id", st, "stores"),
                       ("rider_id", ri, "riders"), ("customer_id", ex, "assignment")]:
    bad = ~o[col].isin(dim[col])
    print(f"orphan {col} vs {name}: {bad.sum()} {o[bad][col].unique()[:5].tolist()}")
for name, df, k in [("customers", cu, "customer_id"), ("stores", st, "store_id"),
                    ("riders", ri, "rider_id"), ("assignment", ex, "customer_id")]:
    print(f"duplicate keys in {name}: {df[k].duplicated().sum()}")
