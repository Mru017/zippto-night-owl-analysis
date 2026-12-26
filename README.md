# Zippto Night Owl🦉: Are Late-Night Orders Making or Losing Money?

**[🚀 Live Interactive Dashboard]([https://streamlit.app](https://zippto-night-owl-analysis-dtom6lqfh9pbhwefmssqn7.streamlit.app/))** | **[📄 Full Report & CFO Memo](REPORT.md)**

> **Executive Summary (3-Line Submission):**
> 1. **Night orders currently lose ₹21.52 each** after fixed store costs (vs. **+₹97.17** for day orders): stores average **33 orders/night** against a **47-order break-even** threshold.
> 2. **The free-delivery waiver burned cash without building a habit:** its night-order lift decayed from **+36.57%** in Week 9 to **-0.03%** by Week 16, cutting night margin per assigned user by **-30.96% (-₹12.48)** with **no daytime halo effect** (`p = 0.23`).
> 3. **Strategic Decision (Conditional Pivot):** End the free-delivery waiver immediately; keep Night Owl running conditionally in **Bengaluru (-₹1.77/order)** and **Mumbai (-₹9.41/order)** on a 4-week review, and pause operations in **Hyderabad (-₹52.14/order)** and **Gurugram (-₹50.65/order)** unless volume scales.

---

## 🎯 Problem Statement
Zippto, a 10-minute grocery delivery app, launched midnight-to-4:00 AM IST delivery across **4 cities** (Bengaluru, Mumbai, Gurugram, and Hyderabad) 8 weeks ago (starting **28 September 2026**) and waived delivery fees for a random half of users (`free_delivery` vs. `control`).
* **The CFO's View:** Late-night operations burn cash due to higher rider payouts and fixed overnight store costs.
* **The Growth Team's View:** Late-night availability and free delivery build sticky customer habits that pay off over time.
* **Objective:** Audit 16 weeks of messy transactional data (~340K raw rows), build unit economics, evaluate the A/B experiment, and deliver an actionable recommendation backed by an interactive dashboard.

---

## 🛠️ How We Solved It (5-Gate Pipeline)

1. **Gate 1 — Forensic Data Cleaning (`audit_m1.py`, `clean_data.py`):**
   * Reduced **340,249 raw rows** to **316,981 verified delivered orders** (`m1_audit.csv`).
   * Converted **102,224 UTC (`legacy_pos`) timestamps** to IST (`+05:30`) *before* classifying the `00:00–04:00` night window, removed **3,702 duplicate rows** and **900 QA test orders**, standardized **13 city spelling variants** into 4 canonical cities, and linked **10,005 negative refund rows** back to their parent orders (preventing 4,303 night refunds stamped 6 hours later from shifting into daytime hours).
2. **Gate 2 — Unit Economics & 12 Business Questions (`solve_gate2.py`):**
   * Built a dual-verified **SQLite + pandas** pipeline (`answers_12.csv`, `unit_economics.csv`) modeling `GMV → Net Revenue → Rider Cost → Packaging → Fixed Night Store Cost (16 stores × 56 nights × ₹2,300)`.
3. **Gate 3 — A/B Experiment Readout & Bonus Modeling (`solve_gate3.py`):**
   * Validated randomization (`21,098` treatment vs. `20,902` control; Chi-square SRM `p = 0.34`) and measured causal impact using **Welch's t-test, Mann-Whitney U, 5,000-resample Bootstrap CIs, Delta Method, and CUPED** (`experiment_readout.csv`).
   * Tested weekly **novelty decay** (`novelty_weekly.csv`), **daytime halo effects** via matched Difference-in-Differences (`halo_effect.csv`), and built a **4-week Monte Carlo demand forecast** by city (`night_forecast.csv`).
4. **Gate 4 — Interactive Dashboard & "Ask the Data" (`app.py`):**
   * Built and deployed a live [Streamlit Dashboard]([https://streamlit.app](https://zippto-night-owl-analysis-dtom6lqfh9pbhwefmssqn7.streamlit.app/)) with dynamic filters (City, Hour Band, Week, Experiment Group), drill-down tables, and a natural-language **"Ask the Data"** query interface powered by an anonymized pre-aggregated dataset (`dashboard_data.parquet`).
5. **Gate 5 — Executive Synthesis & AI Judgment (`REPORT.md`):**
   * Delivered a 1-page **CFO Memo**, full reference tables for **M1–M4 + Bonus**, and an honest **AI Judgment Log** documenting verification checks and edge-case corrections.

---

## 📊 Key Results Snapshot

| Metric | Day (`04:00–24:00`) | Night (`00:00–04:00`) | Key Takeaway |
| :--- | :---: | :---: | :--- |
| **Delivered Orders (Since Launch)** | 144,383 | 29,343 | Night accounts for **16.89%** of volume |
| **Average Order Value (AOV)** | ₹575.30 | ₹475.08 | Smaller night baskets (-₹100.22) |
| **On-Time Delivery %** | 66.58% | 80.31% | Driven by longer 15-min SLA (vs. 10-min day) |
| **Contribution Margin / Order** | **+₹97.17** | **-₹21.52** | Needs **47 orders/store-night** to break even (avg: 33) |
| **Margin / Order (After Refunds)** | +₹86.76 | -₹34.44 | Night refund rate is higher (**2.72%** vs. 1.81%) |

---

## 📁 Repository Structure

| File | Description |
| :--- | :--- |
| [`REPORT.md`](REPORT.md) | Complete submission report: 1-page CFO Memo, AI Judgment Log, M1–M4 tables, SQL queries & Bonus results |
| [`app.py`](app.py) | Live Streamlit dashboard with interactive filters and "Ask the Data" natural-language query tool |
| [`dashboard_data.parquet`](dashboard_data.parquet) | Anonymized pre-aggregated dataset powering the Streamlit app |
| [`build_dashboard_data.py`](build_dashboard_data.py) | Script that aggregates cleaned orders into `dashboard_data.parquet` |
| [`audit_m1.py`](audit_m1.py) | Read-only diagnostic script for initial data quality inspection |
| [`clean_data.py`](clean_data.py) | Assertion-tested M1 cleaning pipeline (`orders_clean.csv`, `m1_audit.csv`) |
| [`solve_gate2.py`](solve_gate2.py) | SQL + pandas unit economics waterfall and 12 business question queries |
| [`solve_gate3.py`](solve_gate3.py) | A/B test statistical readout, novelty decay, DiD halo effect, and 4-week forecast |
| [`m1_audit.csv`](m1_audit.csv) | Issue-by-issue data cleaning audit log with before/after row counts |
| [`unit_economics.csv`](unit_economics.csv) | Contribution margin breakdown by day/night, hour band, and city |
| [`answers_12.csv`](answers_12.csv) | Verified answers and SQL queries for all 12 competition questions |
| [`experiment_readout.csv`](experiment_readout.csv) | Treatment vs. control metrics, CIs, p-values, and CUPED adjustments |
| [`novelty_weekly.csv`](novelty_weekly.csv) | Week-over-week treatment lift tracking (Weeks 9–16) |
| [`halo_effect.csv`](halo_effect.csv) | Difference-in-Differences (DiD) and matched cohort daytime order analysis |
| [`night_forecast.csv`](night_forecast.csv) | 4-week city-level night order forecast (Weeks 17–20) with 95% intervals |
| [`requirements.txt`](requirements.txt) | Python dependencies for the Streamlit deployment |

---

## 🚀 How to Reproduce Locally

1. Place the raw competition CSV/JSON files inside a `data/` folder.
2. Run the pipeline in sequence:
```bash
pip install -r requirements.txt scipy duckdb
python audit_m1.py data
python clean_data.py --data data --out outputs
python solve_gate2.py --data data --out outputs
python solve_gate3.py --data data --out outputs
python build_dashboard_data.py outputs/orders_clean.csv
streamlit run app.py
```
