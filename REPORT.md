# Zippto Night Owl: final report

[Live dashboard](https://zippto-night-owl-analysis-dtom6lqfh9pbhwefmssqn7.streamlit.app/). Data: 3 August to 22 November 2026. Night delivery launched 28 September (week 9).

## M6: CFO memo

**Decision: conditional pivot.** End the free-delivery waiver now. Keep night delivery in Bengaluru and Mumbai on a 4-week review. Pause it in Hyderabad and Gurugram unless volume can rise by about 70%.

**1. Night delivery loses money at today's volume.** Over 8 weeks, night margin was -₹6.32 lakh (-₹21.52 per order) against +₹97.17 per day order. Before store cost a night order earns ₹48.71, so a store needs 47 orders a night to cover ₹2,300. It averaged 33.

**2. The waiver does not pay back.** It cut night margin before store cost per assigned user by 30.96% (-₹12.48); total margin fell ₹7.47 (95% CI ₹1.16 to ₹13.77). The night-order lift faded from 36.57% in week 9 to -0.03% in week 16.

**3. No daytime halo offsets it.** Matched difference-in-differences: -0.034 day orders per night user (p=0.23). Randomised free vs control: +0.039 (p=0.13). Night's higher on-time rate reflects a 15-minute promise (day: 10); actual delivery is slower (12.5 vs 9.1 minutes).

**What the pivot could do** (scenario: every user behaves like the control group, weeks 9-16)

| City | Orders per store-night | Break-even | Margin per night order now | Without waiver |
|---|---|---|---|---|
| Bengaluru | 42 | 37 | -₹1.77 | +₹7.64 |
| Mumbai | 37 | 37 | -₹9.41 | -₹1.11 |
| Gurugram | 21 | 38 | -₹50.65 | -₹46.43 |
| Hyderabad | 22 | 36 | -₹52.14 | -₹43.29 |

Keeping only Bengaluru and Mumbai would move 8-week night margin from -₹6.32 lakh to about +₹0.64 lakh. **After refunds it is still about -₹1.7 lakh**, so continuation is conditional: each city must reach about 47 orders per store-night, or improve margin per order to match, at current refund levels.

**Risks and mitigations**
- **Churn:** 85.72% of night customers ordered at night again. Track weekly retention after removing the waiver, and tell users in advance.
- **Riders:** overnight staff also work days. Offer day shifts where night work is paused (retention impact not measured).
- **Competitors:** a rival may keep free night delivery (not measured). Watch city-level orders.

Figures assume store cost is avoidable when night operations pause. The scenario is a projection, not a tested result: users losing free delivery may order less than the control group.

## M7: AI judgment log

**Where AI accelerated the work:** an assertion-tested cleaning pipeline; SQL and pandas answers for all 12 questions; SRM, bootstrap, CUPED and novelty analysis; the Streamlit dashboard.

**How outputs were verified:** UTC/IST boundary tests; SQL vs pandas cross-checks (all 12 agree); SRM and pre-period balance checks; dashboard night figures matched against the unit economics.

**Where AI was wrong and was corrected:** the first exploratory check reported 1,473 night orders before launch and 757 control users with free night delivery. Both were false. The check had included refund rows, which carry a zero fee and are stamped 6 hours after the order. On delivered orders both counts are zero. In total 4,303 refund rows change day/night label (1,357 night to day, 2,946 day to night), so refunds now inherit the parent order's time.

**Judgment call:** `cost_sheet.json` defines net revenue without refunds. We followed it for Q6 and Q7 and report an after-refunds margin beside it.

**Other corrections:** zero-order store-nights were expected to matter, but none exist (all 896 had orders). The dashboard's question tool first rejected "at night"; this was fixed and retested.

## M1: data quality

| Issue | Detection | Rows | Fix | Before | After |
|---|---|---|---|---|---|
| Exact duplicate rows | All 15 columns identical | 1133 | Keep first | 340249 | 339116 |
| Mixed UTC / IST timestamps | 'Z' suffix (legacy_pos) = UTC. 102224 raw rows | 102044 | Add 5h30m before any night/week flag | 339116 | 339116 |
| City aliases / case / trailing space | 13 raw variants -> 4 cities | 102281 | Explicit alias map | 339116 | 339116 |
| Near-duplicate rows (re-synced copy) | Same order_id+status; 1022 differ in city spelling only, 1547 in UTC/IST stamp | 2569 | All business fields verified equal after IST + city fix; keep one (app row first) | 339116 | 336547 |
| Test / QA orders | is_test=True (all C_TEST_QA, GMV 1.00). 17 more test rows were already removed as duplicates | 900 | Drop | 336547 | 335647 |
| Orphan foreign keys | customer / store / rider not in dimension | 0 | None left after test removal | 335647 | 335647 |
| Refunds as negative rows | status=REFUNDED, id '<parent>-R', 6h after parent | 10005 | Move to refund_amount on parent order | 335647 | 325642 |
| Refund timestamp trap | 4303 flip night/day, 33 cross launch date | 4303 | Night/week/launch flags come from parent order | 325642 | 325642 |
| Cancelled orders | status=CANCELLED | 8661 | Exclude | 325642 | 316981 |

Order: exact duplicates, UTC to IST, city names, remaining duplicates, test orders, refunds, delivered filter.

## M2: unit economics since launch

Margin = 22% × (GMV - discount) + fee - rider - ₹7 packaging - night store cost (16 stores × 56 nights × ₹2,300). "After refunds" deducts the full refunded amount.

| View | Segment | Orders | Margin (₹) | Per order | After refunds |
|---|---|---|---|---|---|
| day_night | day | 144383 | 14030313.76 | 97.17 | 86.76 |
| day_night | night | 29343 | -631513.43 | -21.52 | -34.44 |
| hour_band | 00-04 night | 29343 | -631513.43 | -21.52 | -34.44 |
| hour_band | 06-12 | 30545 | 2981613.32 | 97.61 | 86.85 |
| hour_band | 12-17 | 39435 | 3899384.56 | 98.88 | 88.43 |
| hour_band | 17-22 | 59747 | 5829943.37 | 97.58 | 87.42 |
| hour_band | 22-24 | 14656 | 1319372.51 | 90.02 | 79.39 |
| city_all | Bengaluru | 58749 | 4703279.64 | 80.06 | 69.08 |
| city_all | Gurugram | 31009 | 2250422.17 | 72.57 | 61.79 |
| city_all | Hyderabad | 30642 | 2220952.83 | 72.48 | 62.13 |
| city_all | Mumbai | 53326 | 4224145.68 | 79.21 | 68.22 |
| city_day_night | Bengaluru / day | 48679 | 4721095.36 | 96.98 | 86.48 |
| city_day_night | Bengaluru / night | 10070 | -17815.72 | -1.77 | -15.06 |
| city_day_night | Gurugram / day | 25770 | 2515802.12 | 97.63 | 87.27 |
| city_day_night | Gurugram / night | 5239 | -265379.95 | -50.65 | -63.53 |
| city_day_night | Hyderabad / day | 25581 | 2484849.01 | 97.14 | 87.01 |
| city_day_night | Hyderabad / night | 5061 | -263896.17 | -52.14 | -63.64 |
| city_day_night | Mumbai / day | 44353 | 4308567.26 | 97.14 | 86.62 |
| city_day_night | Mumbai / night | 8973 | -84421.58 | -9.41 | -22.73 |

## M3: answers

| Q | Question | Answer |
|---|---|---|
| 1 | Delivered orders after cleaning (16 weeks) | 316,981 |
| 2 | Net GMV by city since launch, ranked | Bengaluru ₹32,123,771.74; Mumbai ₹29,164,027.49; Gurugram ₹17,017,372.66; Hyderabad ₹16,815,852.52 |
| 3 | Night share of orders since launch (%) | 16.89% |
| 4 | AOV since launch, night vs day | Night ₹475.08; day ₹575.30 |
| 5 | On-time % since launch, night vs day | Night 80.31%; day 66.58% |
| 6 | Contribution margin per order, night vs day | Night -₹21.52; day ₹97.17 |
| 7 | Night contribution margin per order by city (worst first) | Hyderabad, -₹52.14 |
| 8 | Night repeat rate (%) | 85.72% |
| 9 | Refund rate (refunded GMV / GMV), night vs day (%) | Night 2.72%; day 1.81% |
| 10 | Duplicate order rows removed | 3,702 (17 were test rows) |
| 11 | Raw rows stamped in UTC | 102,224 |
| 12 | Night orders per ASSIGNED user since launch, and lift | Free 0.7467; control 0.6501; lift 14.85% |

### SQL (SQLite)

```sql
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
SELECT o.*, 0.22 * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
       r.rider_cost_per_order AS rider, 7.0 AS packaging
FROM since o JOIN rider_cost r ON r.hour = o.hour_ist;

-- Q1
SELECT COUNT(*) FROM orders;

-- Q2
SELECT city, ROUND(SUM(gmv - refund_amount), 2) AS net_gmv
FROM since GROUP BY city ORDER BY net_gmv DESC;

-- Q3
SELECT ROUND(100.0 * AVG(is_night), 2) FROM since;

-- Q4
SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS part, ROUND(AVG(gmv), 2) AS aov
FROM since GROUP BY is_night ORDER BY is_night DESC;

-- Q5
SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS part,
       ROUND(100.0 * AVG(delivered_minutes <= promised_minutes), 2) AS on_time_pct
FROM since GROUP BY is_night ORDER BY is_night DESC;

-- Q6
SELECT 'night' AS part, ROUND((SUM(net_revenue - rider - packaging)
       - (SELECT COUNT(*) * 2300.0 FROM store_nights)) / COUNT(*), 2) AS cm_per_order
FROM econ WHERE is_night = 1
UNION ALL
SELECT 'day', ROUND(AVG(net_revenue - rider - packaging), 2) FROM econ WHERE is_night = 0;

-- Q7
SELECT e.city, ROUND((SUM(net_revenue - rider - packaging)
       - (SELECT COUNT(*) * 2300.0 FROM store_nights n WHERE n.city = e.city)) / COUNT(*), 2) AS cm_per_order
FROM econ e WHERE is_night = 1 GROUP BY e.city ORDER BY cm_per_order;

-- Q8
WITH c AS (SELECT customer_id, COUNT(*) AS n FROM since WHERE is_night = 1 GROUP BY customer_id)
SELECT ROUND(100.0 * AVG(n >= 2), 2) FROM c;

-- Q9
SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS part,
       ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_pct
FROM since GROUP BY is_night ORDER BY is_night DESC;

-- Q10
SELECT COUNT(*) - COUNT(DISTINCT order_id || '|' || status) FROM raw_orders;

-- Q11
SELECT COUNT(*) FROM raw_orders WHERE created_at LIKE '%Z';

-- Q12
WITH per_user AS (
  SELECT a.experiment_group AS grp, a.customer_id, COUNT(o.order_id) AS n
  FROM assignment a
  LEFT JOIN since o ON o.customer_id = a.customer_id AND o.is_night = 1
  GROUP BY a.experiment_group, a.customer_id),
g AS (SELECT grp, COUNT(*) AS users, SUM(n) AS night_orders, 1.0 * SUM(n) / COUNT(*) AS rate
      FROM per_user GROUP BY grp)
SELECT grp, users, night_orders, ROUND(rate, 4) AS per_user,
       ROUND(100.0 * (rate / (SELECT rate FROM g WHERE grp = 'control') - 1), 2) AS lift_pct
FROM g ORDER BY grp DESC;
```

## M4: experiment readout

Split: 21,098 free vs 20,902 control (chi-square p=0.34, no SRM). Pre-launch orders, GMV, margin, AOV and city mix are balanced. Pre-launch conversion is not (86.82% vs 85.77%, p=0.0017); covariate adjustment leaves conclusions unchanged.

| Per assigned user unless stated | Control | Free | Difference (95% CI) | p |
|---|---|---|---|---|
| Conversion | 89.46% | 89.50% | +0.04 pts (-0.55 to 0.63) | 0.89 |
| Night orders | 0.650 | 0.747 | +0.097 (0.067 to 0.126) | <0.001 |
| Night AOV (₹, per order) | 474.54 | 475.54 | +0.99 (-4.21 to 6.19) | 0.71 |
| Margin before store cost (₹) | 371.84 | 364.37 | -7.47 (-13.77 to -1.16) | 0.020 |
| Night margin before store cost (₹) | 40.30 | 27.82 | -12.48 (-14.16 to -10.80) | <0.001 |

Novelty: weekly lift trends down (p<0.001); weeks 15-16 average 3.7% (p=0.23).

Limits: riders and stores are shared between groups, so interference cannot be ruled out. Both groups had night access, so the test cannot show whether night service takes orders from the day.

## Bonus: halo effect

| Comparison (day orders per user, after minus before) | Effect | p |
|---|---|---|
| Randomised: free vs control | +0.039 | 0.13 |
| Night users vs others (descriptive) | -0.053 | 0.09 |
| Matched on city and pre-launch orders (descriptive) | -0.034 | 0.23 |

## Bonus: night order forecast

Trend plus weekday model; backtest error 8.0% (flat model 8.2%), so the trend adds little.

| City | Week | Starts | Forecast | Low 95% | High 95% |
|---|---|---|---|---|---|
| Bengaluru | 17 | 2026-11-23 | 1152 | 1071 | 1237 |
| Bengaluru | 18 | 2026-11-30 | 1131 | 1043 | 1222 |
| Bengaluru | 19 | 2026-12-07 | 1109 | 1017 | 1209 |
| Bengaluru | 20 | 2026-12-14 | 1088 | 991 | 1191 |
| Gurugram | 17 | 2026-11-23 | 633 | 588 | 680 |
| Gurugram | 18 | 2026-11-30 | 629 | 580 | 680 |
| Gurugram | 19 | 2026-12-07 | 623 | 571 | 679 |
| Gurugram | 20 | 2026-12-14 | 618 | 565 | 678 |
| Hyderabad | 17 | 2026-11-23 | 583 | 530 | 642 |
| Hyderabad | 18 | 2026-11-30 | 573 | 517 | 638 |
| Hyderabad | 19 | 2026-12-07 | 564 | 503 | 630 |
| Hyderabad | 20 | 2026-12-14 | 553 | 491 | 625 |
| Mumbai | 17 | 2026-11-23 | 1076 | 994 | 1166 |
| Mumbai | 18 | 2026-11-30 | 1065 | 978 | 1166 |
| Mumbai | 19 | 2026-12-07 | 1056 | 961 | 1159 |
| Mumbai | 20 | 2026-12-14 | 1047 | 948 | 1157 |
| ALL | 17 | 2026-11-23 | 3447 | 3308 | 3589 |
| ALL | 18 | 2026-11-30 | 3401 | 3256 | 3555 |
| ALL | 19 | 2026-12-07 | 3355 | 3199 | 3515 |
| ALL | 20 | 2026-12-14 | 3309 | 3141 | 3478 |

If the decline reflects fading novelty, this may be low; a flat scenario is about 3,580 orders a week. The forecast assumes the current 50/50 waiver, so it does not predict demand after the pivot.
