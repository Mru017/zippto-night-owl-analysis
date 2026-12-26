"""Zippto Night Owl - Gate 1 cleaning pipeline.

Usage:  python clean_data.py --data <folder with raw CSVs> --out <output folder>
Outputs:
  orders_clean.csv  one row per real DELIVERED order (refunds attached, never re-counted)
  m1_audit.csv      issue-by-issue audit with before/after row counts
"""
import argparse
from pathlib import Path

import pandas as pd

LAUNCH = pd.Timestamp("2026-09-28 00:00:00")   # IST
DATA_START = pd.Timestamp("2026-08-03")        # Monday of week 1
CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}
audit = []


def log(issue, detection, rows, fix, before, after):
    audit.append(dict(issue=issue, detection=detection, rows_affected=int(rows),
                      fix=fix, before=int(before), after=int(after)))


def to_ist(created_at: pd.Series) -> pd.Series:
    """'...T..Z' strings are UTC (+05:30); space-separated strings are already IST."""
    is_utc = created_at.str.endswith("Z")
    naive = pd.to_datetime(created_at.str.rstrip("Z").str.replace("T", " "),
                           format="%Y-%m-%d %H:%M:%S")
    return naive + pd.to_timedelta(is_utc.astype(int) * 330, unit="m")


def is_night(ts: pd.Series) -> pd.Series:
    return ts.dt.hour < 4   # 00:00:00 .. 03:59:59 IST


def boundary_tests():
    s = pd.Series([
        "2026-09-27T18:29:59Z",  # 27 Sep 23:59:59 IST: pre-launch, day
        "2026-09-27T18:30:00Z",  # 28 Sep 00:00:00 IST: since launch, night
        "2026-09-27T22:29:59Z",  # 03:59:59 IST: night
        "2026-09-27T22:30:00Z",  # 04:00:00 IST: day
        "2026-09-28 00:00:00",
        "2026-09-28 04:00:00",
    ])
    t = to_ist(s)
    assert list(t >= LAUNCH) == [False, True, True, True, True, True]
    assert list(is_night(t)) == [False, True, True, False, True, False]


def main(data: Path, out: Path):
    boundary_tests()
    out.mkdir(parents=True, exist_ok=True)
    o = pd.read_csv(data / "orders.csv", dtype={"order_id": str})
    stores = pd.read_csv(data / "stores.csv")
    customers = pd.read_csv(data / "customers.csv")
    riders = pd.read_csv(data / "riders.csv")
    assign = pd.read_csv(data / "experiment_assignment.csv")
    n_raw = len(o)

    # 1. exact duplicates
    n = len(o)
    o = o.drop_duplicates()
    log("Exact duplicate rows", "All 15 columns identical", n - len(o),
        "Keep first", n, len(o))

    # 2. timezones (count on RAW rows for Q11)
    raw_utc = pd.read_csv(data / "orders.csv", usecols=["created_at"]).created_at.str.endswith("Z").sum()
    o = o.assign(ist=to_ist(o.created_at))
    log("Mixed UTC / IST timestamps",
        f"'Z' suffix (legacy_pos) = UTC. {raw_utc} raw rows", o.created_at.str.endswith("Z").sum(),
        "Add 5h30m before any night/week flag", len(o), len(o))
    assert (o.created_at.str.endswith("Z") == (o.source_system == "legacy_pos")).all()

    # 3. city spellings
    canon = o.city.str.strip().str.lower().map(CITY_MAP)
    assert canon.notna().all(), "unmapped city spelling"
    changed = (canon != o.city).sum()
    o = o.assign(city=canon)
    log("City aliases / case / trailing space", "13 raw variants -> 4 cities", changed,
        "Explicit alias map", len(o), len(o))
    store_city = o.store_id.map(stores.set_index("store_id").city)
    assert (store_city == o.city).all(), "order city disagrees with store city"

    # 4. near duplicates: same order_id + status after normalisation
    key = ["order_id", "status"]
    payload = ["customer_id", "store_id", "rider_id", "city", "ist", "gmv", "discount",
               "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test"]
    assert (o.groupby(key)[payload].nunique(dropna=False) <= 1).all().all(), "conflicting duplicates"
    g = o[o.duplicated(key, keep=False)].groupby(key)[["created_at"]].nunique()
    time_pairs = int((g.created_at > 1).sum())
    n = len(o)
    o = o.sort_values("source_system").drop_duplicates(key)   # prefers the 'app' row
    log("Near-duplicate rows (re-synced copy)",
        f"Same order_id+status; {n - len(o) - time_pairs} differ in city spelling only, {time_pairs} in UTC/IST stamp", n - len(o),
        "All business fields verified equal after IST + city fix; keep one (app row first)", n, len(o))
    n_dups = n_raw - len(o)
    test_dups = int(pd.read_csv(data / "orders.csv").is_test.sum() - o.is_test.sum())

    # 5. test orders
    test = o.is_test | (o.customer_id == "C_TEST_QA")
    assert (o.is_test == (o.customer_id == "C_TEST_QA")).all()
    n = len(o)
    o = o[~test]
    log("Test / QA orders", f"is_test=True (all C_TEST_QA, GMV 1.00). {test_dups} more test rows were already removed as duplicates", test.sum(),
        "Drop", n, len(o))

    # 6. foreign keys
    orphans = (~o.customer_id.isin(customers.customer_id) | ~o.store_id.isin(stores.store_id)
               | ~o.rider_id.isin(riders.rider_id))
    log("Orphan foreign keys", "customer / store / rider not in dimension", orphans.sum(),
        "None left after test removal", len(o), len(o) - orphans.sum())
    assert not orphans.any()
    assert set(o.customer_id) <= set(assign.customer_id) and assign.customer_id.is_unique

    # 7. refunds: split out, link to parent, inherit the PARENT's time
    ref = o[o.status == "REFUNDED"].copy()
    base = o[o.status != "REFUNDED"].copy()
    ref["parent_id"] = ref.order_id.str.replace(r"-R$", "", regex=True)
    j = ref.merge(base[["order_id", "status", "gmv", "ist"]], left_on="parent_id",
                  right_on="order_id", how="left", suffixes=("", "_p"), validate="one_to_one")
    assert (j.status_p == "DELIVERED").all()
    assert (j.gmv < 0).all() and (-j.gmv <= j.gmv_p + 0.01).all()
    shifted = (is_night(j.ist) != is_night(j.ist_p)).sum()
    crossed = ((j.ist >= LAUNCH) != (j.ist_p >= LAUNCH)).sum()
    log("Refunds as negative rows", "status=REFUNDED, id '<parent>-R', 6h after parent",
        len(ref), "Move to refund_amount on parent order", len(o), len(base))
    log("Refund timestamp trap", f"{shifted} flip night/day, {crossed} cross launch date",
        shifted, "Night/week/launch flags come from parent order", len(base), len(base))
    base["refund_amount"] = base.order_id.map((-j.set_index("parent_id").gmv)).fillna(0.0)

    # 8. status filter
    n = len(base)
    clean = base[base.status == "DELIVERED"].copy()
    log("Cancelled orders", "status=CANCELLED", n - len(clean), "Exclude", n, len(clean))
    assert clean.delivered_minutes.notna().all()

    # 9. derived fields
    clean["net_gmv"] = clean.gmv - clean.refund_amount
    clean["is_night"] = is_night(clean.ist)
    clean["since_launch"] = clean.ist >= LAUNCH
    clean["hour_ist"] = clean.ist.dt.hour
    clean["week"] = (clean.ist.dt.normalize() - DATA_START).dt.days // 7 + 1
    clean["on_time"] = clean.delivered_minutes <= clean.promised_minutes
    clean["experiment_group"] = clean.customer_id.map(assign.set_index("customer_id").experiment_group)

    # 10. integrity checks
    assert clean.order_id.is_unique
    assert clean.week.between(1, 16).all()
    night = clean[clean.is_night]
    assert night.since_launch.all(), "night order before launch"
    night_stores = set(stores[stores.night_enabled].store_id)
    assert night.store_id.isin(night_stores).all(), "night order at non-night store"
    assert (night[night.experiment_group == "free_delivery"].delivery_fee == 0).all()
    assert (night[night.experiment_group == "control"].delivery_fee > 0).all()
    assert abs(clean.refund_amount.sum() + j.gmv.sum()) < 0.01

    cols = ["order_id", "customer_id", "experiment_group", "store_id", "rider_id", "city",
            "ist", "week", "hour_ist", "is_night", "since_launch", "gmv", "discount",
            "delivery_fee", "refund_amount", "net_gmv", "promo_code", "promised_minutes",
            "delivered_minutes", "on_time"]
    clean.sort_values("ist")[cols].to_csv(out / "orders_clean.csv", index=False)
    a = pd.DataFrame(audit)
    a.to_csv(out / "m1_audit.csv", index=False)

    print(a.to_string(index=False))
    print(f"\nRaw rows                : {n_raw}")
    print(f"Q1  delivered orders    : {len(clean)}")
    print(f"Q10 duplicates removed  : {n_dups}")
    print(f"Q11 raw UTC rows        : {raw_utc}")
    print(f"Night delivered orders  : {len(night)}")
    print("All boundary and integrity checks passed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, default=Path("."))
    p.add_argument("--out", type=Path, default=Path("outputs"))
    args = p.parse_args()
    main(args.data, args.out)
