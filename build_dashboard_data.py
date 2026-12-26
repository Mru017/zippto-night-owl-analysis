"""Build dashboard_data.parquet from orders_clean.csv. Usage: python build_dashboard_data.py <orders_clean.csv>"""
import sys, pandas as pd

o = pd.read_csv(sys.argv[1], parse_dates=["ist"])
rider = o.hour_ist.map(lambda h: 58 if h < 4 else 42 if h < 6 or h >= 22 else 34)
o["margin"] = 0.22*(o.gmv-o.discount) + o.delivery_fee - rider - 7
# fixed night store cost: 4 stores x 7 nights x 2300 per city-week, shared by that city-week's night orders
n = o[o.is_night].groupby(["city", "week"]).order_id.transform("size")
o.loc[o.is_night, "margin"] -= 4*7*2300/n
o["hour_band"] = pd.cut(o.hour_ist, [-1, 3, 5, 11, 16, 21, 23],
                        labels=["00-04 night", "04-06", "06-12", "12-17", "17-22", "22-24"]).astype(str)
o["daypart"] = o.is_night.map({True: "night", False: "day"})
o["cust"] = pd.factorize(o.customer_id)[0]     # anonymised
keys = ["cust", "city", "store_id", "week", "hour_band", "daypart", "experiment_group"]
cube = o.groupby(keys, as_index=False).agg(orders=("order_id", "size"), gmv=("gmv", "sum"),
    refunds=("refund_amount", "sum"), on_time=("on_time", "sum"), margin=("margin", "sum"))
cube.to_parquet("dashboard_data.parquet", index=False, compression="zstd")

night = cube[(cube.daypart == "night") & (cube.week >= 9)]
assert cube.orders.sum() == len(o) and abs(night.margin.sum() + 631513.43) < 1
print(len(cube), "rows")
