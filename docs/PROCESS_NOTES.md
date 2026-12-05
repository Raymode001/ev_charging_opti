# Process notes (internal): what we did, in what order, and why

For the team. The *reference* (code, data, formulas, every number) is [`PROJECT_GUIDE.md`](../PROJECT_GUIDE.md). This document is the *story*: the sequence of analyses, what each notebook shows, the dead ends, how we responded to course-staff feedback, and which modelling choices the report has to defend.

---

## 0. Where the project direction came from

| Source | What it asked for | Where we addressed it |
|---|---|---|
| Original proposal | Minimize the site's daily peak; compare with uncontrolled and equal sharing; prices as an extension | Core LP (§2 below) |
| Course project rubric | Good: simplified model + benchmarks. Very good: + sensitivity analysis. Excellent: integrate one or two real complexities | Sensitivity (§3), uncertainty (§5–7) |
| Professor (via teammates) | Be as close to reality as possible: real-life uncertainty and "chaos", hence **adaptive** and **robust** optimization | Online simulation (§5), robust MPC (§6), adaptive MPC (§7) |
| `plan.md` (Raymond) | (1) Robust MPC with per-car departure uncertainty; (2) adaptive MPC with past-weekday scenarios | §6, §7, and the mapping table in §9 |
| TA meeting, Nov 23 (Granola notes) | See below | §7, §8 |

### TA meeting (Nov 23): who said what
The Granola notes label two speakers. **Speaker A is the TA/advisor (our grader). Speaker B is Raymond presenting** (the meeting is titled "Raymond G").

**TA (Speaker A):**
- **Prefers adaptive:** "adaptive seems more like a better model to me". Assuming no more cars arrive after each re-optimization is a weak assumption for most of the day.
- **Learn future demand from data:** "since you already have historical data… what's the probability that 1 vehicle comes afterwards, 2 vehicles come afterwards?"
- **Don't call it an MDP in the report:** just say "from data we estimate our demand for the rest of the day."
- **Literature hook:** arrivals are often modelled as Poisson or exponential. Cite it, "fit the data to this model", and check it works.
- **Robust is fine if time is short;** adaptive is preferred if feasible.
- **Grading:** "you don't even have to have good results", "we can see that you have tried many things". Sensitivity analysis is optional.

**Raymond (Speaker B):**
- **Objective:** a single one, the peak charging power. The team moved away from peak + energy "to incorporate more later course material".
- **Three formulations:** deterministic (described as a MIP, "already modeled"); robust ("perturbs the departure time of every car"); adaptive ("past maybe 4 or 8 Tuesdays… assign probabilities").
- **Online re-optimization** whenever a car arrives, i.e. MPC.

**Terminology clash to resolve in the report.** The meeting used "robust" for *re-optimize on each arrival, assuming no further arrivals*. That is what we call the **deterministic MPC**. Raymond also described robust as perturbing departures, which is what we built as the **robust MPC** (uncertainty sets). The report uses:

| Name in the report | What it is |
|---|---|
| **Offline LP / oracle** | Knows the whole day in advance |
| **Deterministic MPC** | Re-optimizes every 15 min; only cars present; trusts stated departures |
| **Robust MPC** | Deterministic MPC, but each car's departure lies in an uncertainty set |
| **Adaptive MPC** | Here-and-now rates, plus wait-and-see rates over scenarios of the rest of the day |

**Raymond's deterministic MIP** isn't in the repo. Our offline model is an **LP**: there are no integer decisions unless the minimum rate becomes semi-continuous. If Raymond's version has integer variables (e.g. on/off charging), decide whether the report presents the LP, the MIP or both.

---

## 1. Data (`acn/fetch.py`, `acn/clean.py`, `dataset_EDA.ipynb` → superseded)
- **Download:** we pulled every session for Caltech, JPL and Office 1 from the ACN-Data API (68,745 sessions). The original EDA notebook downloaded a single day because of a sort-direction bug.
- **Cleaning:** times converted UTC → Pacific; 15 data-quality flags; nothing deleted.
- **Quirks found:**
  - a 106-day outage in Aug–Nov 2020;
  - the COVID collapse;
  - Caltech's fee change in Nov 2018;
  - a DC fast charger;
  - unpadded IDs in Oct 2018;
  - requested energy ≈ 1.6× delivered;
  - stated departures off by more than 2 h for 39% of sessions.
- **Choice:** JPL, 2019-01 → 2020-02 is the main dataset: pre-COVID, about 65 sessions per weekday, 97% app users.
- **Integrity:** 28 automated checks that the raw API pages, session CSVs and clean CSVs agree.

## 2. Core model and baselines (`notebooks/core_results.ipynb`)
- **Model:** 15-minute slots, fractional availability, energy target = `kWhDelivered`, rates capped at 6.656 kW. An LP minimizes the daily peak.
- **Baselines:** uncontrolled (full power from plug-in); equal sharing (the cap split among cars still charging).
- **Result under perfect information:** 254 → 81 kW median peak (−67%). Equal sharing needs a 144 kW cap to deliver everything.
- **Not good enough yet:** this assumes every car can draw 6.656 kW and that we know the future.

## 3. Sensitivity (`notebooks/sensitivity.ipynb`)
- **Per-car charging rates** estimated from each driver's history (rates are bimodal, about 3.3 / 6 kW). The headline becomes **58.5%** (95% CI 58.1–59.2). The drop is mostly because the uncontrolled peak was inflated.
- Charger max, minimum rate (6/8/16 A), Caltech vs JPL, and day type (quiet alternate Fridays).

## 4. Two-stage stochastic site cap (`notebooks/two_stage.ipynb`)
- **Stage 1:** commit to a monthly power cap (demand charge ≈ SCE TOU-8, $20/kW-month).
- **Stage 2:** schedule each historical day under the cap, with a penalty for unmet energy.
- **Solution:** exact, via tabulated convex value functions; validated against the extensive form.
- **Results:** VSS $55/weekday, EVPI $23/weekday. Out of sample, the two-stage cap beats the mean-day, median-day and worst-day plans.
- This is adaptive optimization at the **planning** level (L15 form). §7 is adaptive at the **operational** level.

## 5. Realistic online simulation: departures are uncertain (`notebooks/online_uncertainty.ipynb`)
- **Simulator:** the controller re-plans every 15 minutes, sees only cars that have arrived, trusts the drivers' **first** stated departure, and cars leave at their **actual** time.
- **The finding that changed the story:**
  - offline LP 84 kW / 0% unmet;
  - deterministic MPC 98 kW / **10.2% unmet**;
  - **equal sharing at the same peak: 3.5% unmet.**

  A peak-minimizing optimizer *defers* charging, so it is the most fragile policy when departures are uncertain.
- **Hedges tried:**
  - a cautious shift of the estimate (5.5%);
  - a minimum-progress rate (8 A: 3.0% at 105 kW);
  - "no departure info" variants.

## 6. Robust MPC (`acn/online.py`, estimator `robust_g<Γ>`)
- **Uncertainty set:** each car's departure lies in [stated + μᵢ − Γσᵢ, ∞), with μᵢ and σᵢ from that driver's own history.
- **Why not a budget across cars:** each car's energy constraint involves only its own departure, so a budget across cars collapses to the per-car worst case (constraint-wise robustness, L14).
- **Results (median over 303 weekdays):**

  | Γ | Peak | Unmet |
  |---|---|---|
  | 0 | 96 kW | 11.0% |
  | 0.5 | 117 kW | 4.0% |
  | 1 | 133 kW | 1.6% |
  | 1.5 | 144 kW | 0.7% |

  This is the price-of-robustness curve. Equal sharing still sits slightly below it.
- **Insight:** the minimum-progress constraint is itself a robust constraint, with the **widest** uncertainty set (any departure time). It does better than σ-intervals because departure errors are heavy-tailed.

## 7. Adaptive MPC (`acn/adaptive.py`), following `plan.md` and the TA's advice
- **Structure:**
  - here-and-now: this slot's rates;
  - scenarios: the rest of today as it happened on the **4** most recent same weekdays (past data only);
  - wait-and-see: per-scenario future rates;
  - objective: expected peak plus the unmet penalty.
- **Why empirical scenarios, not Poisson:** we tested the TA's suggestion (§8). Arrivals aren't Poisson, and the day-type mixture matters.
- **Why 4 weeks:** last week's same weekday alone is uncorrelated with today (−0.08), because of the alternating quiet Fridays. Four weeks mix both day types in their real proportion.
- **Validation:** a unit test shows it reaches the exact optimal peak when a scenario foresees the morning wave.
- **Variants run:** adaptive (bias-corrected departures); adaptive + robust (Γ = 0.5).
- **Results** (297 weekdays):
  - adaptive: **86 kW / 7.2%**, against 96 kW / 11.0% for the deterministic MPC with the same estimate. That is worth $41/day and closes 34% of the gap to the oracle.
  - adaptive + robust (Γ = 0.5): 104 kW / 3.6%, the best optimization policy.
  - Equal sharing (1.4× cap: 118 kW / 1.1%) still has the lowest combined cost. Departures, not arrivals, are the binding uncertainty.

## 8. Arrival model check (TA: "fit the data to this model")
JPL weekdays, arrivals per hour:

| Window | Variance / mean | Poisson? |
|---|---|---|
| Whole day, all weekdays | 5.7 | No: mixture of busy and quiet days |
| Busy days only | 0.34 | No: more regular than Poisson (commuters) |
| 6–9 am wave | 3.1–4.6 | No: over-dispersed |
| Midday | ≈ 1.0–1.5 | Roughly |

Conclusion: a single-rate Poisson model doesn't fit, so we use historical days as scenarios. This keeps the time-of-day profile, the day-type mix, and the correlation between each arrival's time, dwell and energy.

## 9. `plan.md` → what we built

| `plan.md` item | Built? | Where / note |
|---|---|---|
| Robust MPC: no future-scenario estimation | ✅ | `online.py` |
| Objective: daily peak | ✅ | |
| Energy by departure; max power per car | ✅ | per-car observed rates |
| One car per charger | ≈ | holds in the data (1 overlap flagged); not an explicit constraint |
| Decision: site power per 15 min | ✅ (finer) | per-car rates; site power = sum |
| Departure early or late | ✅ | uncertainty set with Γ |
| Per-car budget uncertainty | ✅ (adapted) | per-car interval; a budget across cars is equivalent here (see §6) |
| Re-optimize on arrival/departure | ✅ (stronger) | every 15 min |
| Re-optimize when a driver edits inputs | ❌ | we use the first stated input only (90% never edit) |
| Adaptive: here-and-now = current slot | ✅ | `adaptive.py` |
| Adaptive: wait-and-see = future slots | ✅ | |
| Scenarios = past same weekdays, rest of day | ✅ | K = 4 |
| Equal probabilities | ✅ | |

## 10. Things we tried that didn't work (worth one slide: "we tried many things")
- **Deterministic MPC trusting stated departures:** worse than equal sharing at the same peak.
- **"No departure info":** 50% unmet at a tiny peak.
- **A single cautious shift for everyone:** helps (5.5%) but is cruder than per-driver sets.
- **Per-driver σ-intervals (robust):** better than deterministic, still slightly behind equal sharing.
- **LP schedules looked speckled:** a non-unique optimum. Fixed with a smoothing tie-break that keeps the same peak.
- **Daily blocks dropped overnight Caltech sessions:** a weekly mode keeps them, with no change in results.

## 11. Deliverables (`report/`)
- `report.md` → `report.pdf`: technical report, 8 pages.
- `slides.md` → `slides.pdf`: 15-slide Beamer deck.
- `video_script.md`: 5-minute script (export the video as .mp4).
- Rebuild: `cd report && pandoc report.md -o report.pdf --pdf-engine=xelatex && pandoc slides.md -t beamer -o slides.pdf --pdf-engine=xelatex`.

## 12. Open items before submission
- Confirm Lit. [4]'s venue and authors (`LITERATURE.md`).
- Decide on Raymond's MIP vs our LP for the "deterministic" section.
- Caltech transformer limit: 150 kW (acnportal) vs 300 kW (info page). It isn't used in the main results, but mention it if you discuss site caps.
- AI-use disclosure statement (draft in the report appendix).
- Fill in team names and the video link in the `report.md` / `slides.md` front matter.

## 13. Final merge (Dec 5): one storyline
- **Team decisions:**
  - our code is the baseline;
  - fold in Janhavi's uncertainty elements, but only **energy need** (real data); prices, derating and supply go to future work;
  - one storyline, not complementary analyses;
  - compare re-planning **day-ahead vs hourly vs every 15 min**;
  - keep the two-stage monthly cap as a short final section;
  - focus on peak (kW), not money; the tariff (from OpenEI) sets only a trade-off weight;
  - add a **minimum-progress guarantee** at 6 A to every optimization policy. This is a continuous stand-in for a minimum charging rate: without it 45% of cars fall behind the 6 A pace; with it none do. It does not stop a car that is ahead of pace from briefly charging below 6 A (4.9% of charging slots); that needs a MIP.
- **From Janhavi's notebook:**
  - kept: energy forecast = 0.62 × request; the robust energy range up to the request; the train/test idea (made strictly causal with an expanding window).
  - not kept: her uncontrolled baseline, which charged only the forecast energy; day-ahead plans that know arrivals in advance; "recourse" with full hindsight.
- **Result:** the best policy *plans* with optimization (day-ahead cap from the last 4 same weekdays, two-stage) and shares the cap fairly in real time: 91 kW, 4.9% unmet. Among real-time optimizers, adaptive + robust every 15 min is best: 110 kW, 3.3%.
- **External review (Dec 5) and fixes:**
  - the controller's charging rates are now causal (past sessions only), as are the day-ahead cap's past days. This raised real-time optimizers' unmet energy by 0.6–1.7 points; day-ahead was unchanged.
  - minimum progress is now described as a progress guarantee, not a per-slot hardware minimum.
  - the mean-peak comparison is no longer called VSS; train and test figures are labelled.
  - online dollar figures are labelled as proxy scores.
- **Files:** `acn/forecast.py`, `acn/controller.py`, `acn/day_ahead.py`, `acn/run_final.py`, `notebooks/main_results.ipynb`; report, slides and script rewritten around it.
