"""Gate 3: experiment readout, novelty, halo effect, 4-week night forecast.
Usage: python solve_gate3.py --data <raw folder> --out <folder holding orders_clean.csv>
"""
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats

rng = np.random.default_rng(42)
B = 5000

def compare(t, c, boot=True, mw=True):
    """Per-user metric: Welch CI/p, Mann-Whitney p, bootstrap CI (treatment - control)."""
    t, c = np.asarray(t, float), np.asarray(c, float)
    d = t.mean() - c.mean(); se = np.sqrt(t.var(ddof=1)/len(t) + c.var(ddof=1)/len(c))
    r = dict(control=c.mean(), treatment=t.mean(), diff=d, lift_pct=100*d/c.mean() if c.mean() else np.nan,
             ci_low=d-1.96*se, ci_high=d+1.96*se, p_value=stats.ttest_ind(t, c, equal_var=False).pvalue)
    if mw: r["p_mannwhitney"] = stats.mannwhitneyu(t, c).pvalue
    if boot:
        bs = [rng.choice(t, len(t)).mean() - rng.choice(c, len(c)).mean() for _ in range(B)]
        r["boot_low"], r["boot_high"] = np.percentile(bs, [2.5, 97.5])
    return r

def ratio(u, num, den):
    """Per-order metric with orders clustered in users (delta method)."""
    out = []
    for g in ("free_delivery", "control"):
        x = u[u.experiment_group == g]
        y, n = x[num].to_numpy(float), x[den].to_numpy(float)
        est = y.sum()/n.sum()
        out.append((est, np.var(y - est*n, ddof=1)/(len(x)*n.mean()**2)))
    (t, vt), (c, vc) = out
    d, se = t-c, np.sqrt(vt+vc)
    return dict(control=c, treatment=t, diff=d, lift_pct=100*d/abs(c), ci_low=d-1.96*se,
                ci_high=d+1.96*se, p_value=2*stats.norm.sf(abs(d/se)))

def main(data, out):
    cost = json.loads((data/"cost_sheet.json").read_text())
    o = pd.read_csv(out/"orders_clean.csv", parse_dates=["ist"])
    a = pd.read_csv(data/"experiment_assignment.csv")
    cu = pd.read_csv(data/"customers.csv")
    rc = pd.read_csv(data/"cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
    assert (a.assigned_at == "2026-09-28").all() and (cu.signup_date <= "2026-08-03").all()
    o["cm"] = (cost["gross_margin_on_goods"]*(o.gmv-o.discount) + o.delivery_fee
               - o.hour_ist.map(rc) - cost["packaging_cost_per_order"])
    post, pre = o[o.since_launch], o[~o.since_launch]
    n_nights = (o.ist.max().normalize() - pd.Timestamp("2026-09-28")).days + 1
    store_per_night_order = 16*n_nights*cost["night_store_cost_per_store_per_night_inr"]/post.is_night.sum()

    u = a.merge(cu, on="customer_id").set_index("customer_id")
    def add(name, s): u[name] = s.reindex(u.index).fillna(0)
    for tag, d in (("pre", pre), ("post", post)):
        g = d.groupby("customer_id")
        add(f"{tag}_orders", g.size()); add(f"{tag}_gmv", g.gmv.sum()); add(f"{tag}_cm", g.cm.sum())
        add(f"{tag}_refunds", g.refund_amount.sum())
    for tag, d in (("night", post[post.is_night]), ("day", post[~post.is_night])):
        g = d.groupby("customer_id")
        add(f"{tag}_orders", g.size()); add(f"{tag}_gmv", g.gmv.sum()); add(f"{tag}_cm", g.cm.sum())
        add(f"{tag}_fee", g.delivery_fee.sum())
    u["pre_conv"] = (u.pre_orders > 0)*1.0
    u["conv"] = (u.post_orders > 0)*1.0; u["night_conv"] = (u.night_orders > 0)*1.0
    u["cm_after_refunds"] = u.post_cm - u.post_refunds
    u["cm_alloc"] = u.post_cm - store_per_night_order*u.night_orders
    T, C = u[u.experiment_group == "free_delivery"], u[u.experiment_group == "control"]

    rows = []
    chi = stats.chisquare([len(T), len(C)])
    rows.append(dict(section="srm", metric="users (chi-square vs 50/50)", control=len(C), treatment=len(T),
                     diff=chi.statistic, p_value=chi.pvalue))
    for m in ["pre_conv", "pre_orders", "pre_gmv", "pre_cm", "pre_refunds"]:
        rows.append(dict(section="balance", metric=m, **compare(T[m], C[m], boot=False)))
    rows.append(dict(section="balance", metric="pre_aov", **ratio(u, "pre_gmv", "pre_orders")))
    tab = pd.crosstab(u.city, u.experiment_group)
    rows.append(dict(section="balance", metric="city mix (chi-square)", p_value=stats.chi2_contingency(tab)[1]))
    for m in ["conv", "night_conv", "post_orders", "night_orders", "day_orders",
              "post_cm", "night_cm", "day_cm", "cm_after_refunds", "cm_alloc", "night_fee"]:
        rows.append(dict(section="effect", metric=m+" per assigned user", **compare(T[m], C[m])))
    for name, num, den in [("AOV all", "post_gmv", "post_orders"), ("AOV night", "night_gmv", "night_orders"),
                           ("CM per order all", "post_cm", "post_orders"),
                           ("CM per night order (before store)", "night_cm", "night_orders")]:
        rows.append(dict(section="effect", metric=name, **ratio(u, num, den)))
    # CUPED: adjust for pre-period behaviour
    for m, cov in [("night_orders", "pre_orders"), ("post_cm", "pre_cm")]:
        theta = np.cov(u[m], u[cov])[0, 1]/u[cov].var()
        adj = u[m] - theta*(u[cov]-u[cov].mean())
        rows.append(dict(section="cuped", metric=m, **compare(adj[T.index], adj[C.index], boot=False, mw=False)))
    # sensitivity: regression-adjust for every pre-period covariate (robust HC1 SE)
    Z = np.column_stack([u[["pre_conv", "pre_orders", "pre_gmv", "pre_cm"]], pd.get_dummies(u.city, drop_first=True)]).astype(float)
    M = np.column_stack([np.ones(len(u)), (u.experiment_group == "free_delivery")*1.0, Z - Z.mean(0)])
    bread = np.linalg.inv(M.T @ M)
    for m in ["conv", "night_orders", "day_orders", "post_cm"]:
        y = u[m].to_numpy(float); beta = bread @ M.T @ y; e = y - M @ beta
        V = bread @ ((M*e[:, None]**2).T @ M) @ bread * len(y)/(len(y)-M.shape[1])
        se = np.sqrt(V[1, 1])
        rows.append(dict(section="adjusted", metric=m, diff=beta[1], ci_low=beta[1]-1.96*se,
                         ci_high=beta[1]+1.96*se, p_value=2*stats.norm.sf(abs(beta[1]/se))))
    readout = pd.DataFrame(rows); readout.to_csv(out/"experiment_readout.csv", index=False)

    # ---- novelty ----
    weeks = list(range(9, 17))
    def weekly(d): return d.groupby(["customer_id", "week"]).size().unstack(fill_value=0).reindex(index=u.index, columns=weeks, fill_value=0)
    wk = weekly(post[post.is_night])
    nov = pd.DataFrame([dict(week=w, **compare(wk.loc[T.index, w], wk.loc[C.index, w], boot=False, mw=False)) for w in weeks])
    nov.to_csv(out/"novelty_weekly.csv", index=False)
    cmw = post.groupby(["customer_id", "week"]).cm.sum().unstack(fill_value=0).reindex(index=u.index, columns=weeks, fill_value=0)
    for i, w in enumerate(weeks):
        r = compare(cmw.loc[T.index, w], cmw.loc[C.index, w], boot=False, mw=False)
        nov.loc[i, ["cm_diff_per_user", "cm_ci_low", "cm_ci_high"]] = r["diff"], r["ci_low"], r["ci_high"]
    nov.to_csv(out/"novelty_weekly.csv", index=False)
    late = compare(cmw.loc[T.index, [15, 16]].mean(axis=1), cmw.loc[C.index, [15, 16]].mean(axis=1), boot=False, mw=False)
    print("weeks 15-16 weekly CM diff", {k: round(float(v), 4) for k, v in late.items()})
    lo_n = compare(wk.loc[T.index, [15, 16]].mean(axis=1), wk.loc[C.index, [15, 16]].mean(axis=1), boot=False, mw=False)
    print("weeks 15-16 night order lift", {k: round(float(v), 4) for k, v in lo_n.items()})
    x = np.array(weeks) - np.mean(weeks)
    slope = pd.Series(wk.to_numpy() @ x / (x**2).sum(), index=u.index)
    early_late = wk[[15, 16]].mean(axis=1) - wk[[9, 10]].mean(axis=1)
    trend = compare(slope[T.index], slope[C.index], boot=False, mw=False)
    el = compare(early_late[T.index], early_late[C.index], boot=False, mw=False)

    # ---- halo ----
    h = []
    def did(name, grp, base, col_pre="pre_day", col_post="day_orders"):
        d = u[col_post]-u[col_pre]
        r = compare(d[grp], d[base], boot=False, mw=False)
        h.append(dict(analysis=name, n_treat=len(grp), n_ctrl=len(base), pre_treat=u.loc[grp, col_pre].mean(),
                      pre_ctrl=u.loc[base, col_pre].mean(), post_treat=u.loc[grp, col_post].mean(),
                      post_ctrl=u.loc[base, col_post].mean(), did=r["diff"], ci_low=r["ci_low"],
                      ci_high=r["ci_high"], p_value=r["p_value"]))
    u["pre_day"] = u.pre_orders   # no night service before launch
    did("RANDOMISED: free delivery vs control, day orders", T.index, C.index)
    ad, non = u.index[u.night_orders > 0], u.index[u.night_orders == 0]
    did("OBSERVATIONAL: night users vs non-night users", ad, non)
    # exact matching on city + pre-period order count
    u["adopt"] = u.night_orders > 0
    u["chg"] = u.day_orders - u.pre_day
    cell = u.groupby(["city", "pre_orders", "adopt"]).chg.agg(["mean", "size", "var"]).unstack("adopt").dropna()
    w = cell[("size", True)]/cell[("size", True)].sum()
    eff = (w*(cell[("mean", True)]-cell[("mean", False)])).sum()
    se = np.sqrt((w**2*(cell[("var", True)].fillna(0)/cell[("size", True)] + cell[("var", False)].fillna(0)/cell[("size", False)])).sum())
    h.append(dict(analysis="MATCHED on city + pre orders", n_treat=int(cell[("size", True)].sum()),
                  n_ctrl=int(cell[("size", False)].sum()), did=eff, ci_low=eff-1.96*se, ci_high=eff+1.96*se,
                  p_value=2*stats.norm.sf(abs(eff/se))))
    halo = pd.DataFrame(h); halo.to_csv(out/"halo_effect.csv", index=False)

    # pre-trend: weekly day orders per user, night users vs others
    dayw = o[~o.is_night].groupby(["week", o.customer_id.isin(ad)]).size().unstack()
    dayw[True] /= len(ad); dayw[False] /= len(non)

    # ---- interference diagnostics ----
    diag = o.groupby(["since_launch", "is_night"]).agg(orders=("order_id", "size"), on_time=("on_time", "mean"),
                                                        mins=("delivered_minutes", "mean"))
    day_grp = post[~post.is_night].groupby("experiment_group").on_time.mean()
    night_riders = post[post.is_night].rider_id.unique()
    shared = np.isin(night_riders, post[~post.is_night].rider_id.unique()).mean()

    # ---- forecast ----
    night = post[post.is_night]
    daily = night.groupby([night.ist.dt.normalize(), "city"]).size().unstack()
    dates = pd.date_range("2026-09-28", periods=56); daily = daily.reindex(dates, fill_value=0)
    future = pd.date_range(dates[-1] + pd.Timedelta(days=1), periods=28)
    def X(t, dow, trend=True):
        cols = [np.ones(len(t))] + ([t] if trend else []) + [(dow == k)*1.0 for k in range(1, 7)]
        return np.column_stack(cols)
    def fit(y, t, dow, trend):
        M = X(t, dow, trend); beta = np.linalg.lstsq(M, np.log(y), rcond=None)[0]
        return beta, np.log(y)-M@beta, np.linalg.pinv(M.T@M)
    t = np.arange(84); dow = dates.append(future).dayofweek.to_numpy()
    bt = []
    for city in daily.columns:
        y = daily[city].to_numpy()
        for name, tr in (("trend+weekday", True), ("flat+weekday", False)):
            beta = fit(y[:42], t[:42], dow[:42], tr)[0]
            p = np.exp(X(t[42:56], dow[42:56], tr)@beta)
            bt.append((city, name, 100*np.abs(p-y[42:]).sum()/y[42:].sum()))
    bt = pd.DataFrame(bt, columns=["city", "model", "wape"]).pivot(index="city", columns="model", values="wape")
    best = bt.mean().idxmin(); use_trend = best.startswith("trend")
    fc, sims_total = [], 0
    for city in daily.columns:
        y = daily[city].to_numpy()
        beta, res, inv = fit(y, t[:56], dow[:56], use_trend)
        Xf = X(t[56:], dow[56:], use_trend)
        draws = rng.multivariate_normal(beta, inv*res.var(ddof=len(beta)), B)
        sims = np.exp(draws@Xf.T + rng.choice(res, (B, 28)))
        wk_s = sims.reshape(B, 4, 7).sum(axis=2); sims_total = sims_total + wk_s
        point = np.median(wk_s, axis=0); lo, hi = np.percentile(wk_s, [2.5, 97.5], axis=0)
        for i in range(4):
            fc.append(dict(city=city, week=17+i, week_start=future[7*i].date(), forecast=point[i], low95=lo[i], high95=hi[i]))
    lo, hi = np.percentile(sims_total, [2.5, 97.5], axis=0)
    for i in range(4):
        fc.append(dict(city="ALL", week=17+i, week_start=future[7*i].date(), forecast=np.median(sims_total[:, i]), low95=lo[i], high95=hi[i]))
    fc = pd.DataFrame(fc); fc.to_csv(out/"night_forecast.csv", index=False)

    pd.set_option("display.width", 220)
    print(readout.round(4).to_string(index=False)); print("\nNOVELTY\n", nov.round(4).to_string(index=False))
    print("slope diff", {k: round(float(v), 5) for k, v in trend.items()}); print("late-early", {k: round(float(v), 5) for k, v in el.items()})
    print("\nHALO\n", halo.round(4).to_string(index=False)); print(dayw.round(4).to_string())
    print("\nDIAG\n", diag.round(4)); print(day_grp.round(4), "night riders also doing days:", shared)
    print("store cost per night order", store_per_night_order)
    print("\nBACKTEST WAPE\n", bt.round(2), "\nchosen", best); print(fc.round(0).to_string(index=False))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, default=Path(".")); p.add_argument("--out", type=Path, default=Path("outputs"))
    x = p.parse_args(); main(x.data, x.out)
