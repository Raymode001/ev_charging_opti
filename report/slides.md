---
title: "Charging Under Uncertainty"
subtitle: "Peak-minimizing EV scheduling at a workplace site — 15.C57 Term Project"
author: "Alex Groiser, Janhavi Deshpande, Raymond Gong"
date: "December 2026"
theme: "metropolis"
aspectratio: 169
header-includes:
  - \setbeamertemplate{navigation symbols}{}
---

# The problem

- A workplace garage is built and contracted for its **peak power**
- Uncontrolled charging: everyone plugs in at 7–8 am, giving a **sharp morning peak**
- But cars stay parked **7–9 hours** and need far less time than that
- **Question:** how much can scheduling cut the peak, *and how much of that remains when the future is unknown?*

# Data: real and chaotic

- ACN-Data (Caltech): JPL garage, **297 weekdays** (Jan 2019 – Feb 2020), ~65 cars/day
- Three uncertainties, all measured:
  - **Departures:** 39% of stated times off by more than 2 h; 35% leave *earlier*
  - **Energy:** drivers take only 0.62 of what they request
  - **Arrivals:** not Poisson. Quiet alternate Fridays; a quiet morning predicts a quiet afternoon (corr. 0.59)

![](../results/figures/final_departure_error.png){height=42%}

# The method: schedule every car, every 15 minutes

![](../results/figures/final_typical_day.png){height=45%}

- An LP sets each car's rate per 15-min slot to **minimize the site's peak**, delivering all energy with a 6 A minimum pace
- With perfect information: median peak **210 → 86 kW (−58%)**

\hfill\small\textit{Live demo: artifact, Nominal tab}

# What we tried: replaying 297 real days as an operator

- **Causal replay:** the controller sees only arrived cars, *stated* departures and *forecasts* from past data

| Policy | What it adds |
|---|---|
| Deterministic MPC | re-plan, trusting the inputs |
| Robust MPC (L13–14) | per-driver uncertainty sets (Γ) |
| Adaptive MPC (L15) | rest-of-day scenarios from 4 past weekdays |
| Day-ahead (two-stage) | a cap at 03:00, shared equally |

- Trusting drivers: **11.4%** unmet. Robust Γ = 0.5: **3.7%**, for +19 kW of peak

\hfill\small\textit{Live demo: artifact, Robust tab}

# The strategy that won: a day-ahead cap

1. **Look back:** the same weekday over the last 4 weeks, past data only
2. **03:00, stage 1:** a two-stage model picks the cap that balances its demand cost against the expected unmet energy
3. **During the day, stage 2:** share the cap equally among the cars still charging; no forecasts needed

\vspace{0.5em}

- Median cap **93 kW**, realized peak **91 kW** (57% below uncontrolled)
- **4.9%** unmet on the median day; **87%** of sessions fully charged, the rest get about 80%

\hfill\small\textit{Live demo: artifact, Adaptive tab (day-ahead cap)}

# Results on 297 real days

![](../results/figures/final_frontier.png){height=66%}

Medians over 297 weekdays; lower-left is better. Hourly re-planning costs 5–13 kW.

\hfill\small\textit{Live demo: artifact, Findings tab}

# Recommendations

1. Don't deploy a peak-minimizer that trusts driver inputs
2. **Learn the day's cap from recent same weekdays, then share it fairly:** 57% below uncontrolled; 87% of sessions fully charged, the rest get about 80%
3. If optimizing in real time: add robustness and re-plan every 15 minutes
4. Size the monthly contract with a two-stage model, not the average day

# Planning the monthly cap (two-stage)

![](../results/figures/final_two_stage_cap.png){width=56%}

Two-stage cap **102 kW** (95% of days fully served). The mean-day plan (78 kW) falls short on **70%** of test days

**Takeaway:** optimization pays off by planning capacity from history, not by micro-managing every car

# Backup slides

Details behind the results: the model, perfect information, all results, re-planning cadence, related work and next steps.

# Model: peak-minimizing LP

$$
\begin{aligned}
\min\quad & P \\
\text{s.t.}\quad & \textstyle\sum_i r_{it} \le P && \forall t \\
& \textstyle\sum_t r_{it}\,\Delta t = E_i && \forall i \\
& 0 \le r_{it} \le a_{it}\,p_i && \forall i,t \\
& \textstyle\sum_{s\le t} r_{is}\,\Delta t \ \ge\ \min(E_i,\ 1.25\text{ kW}\times\text{hours plugged in}) && \forall i,t
\end{aligned}
$$

- 15-min slots; $a_{it}$ = fraction of the slot plugged in; $p_i$ = the car's own rate
- **Minimum-progress guarantee:** by any moment, at least what 6 A since plug-in would give (continuous stand-in for a minimum rate; an exact "off or at least 6 A" rule needs a MIP)
- Benchmarks: **uncontrolled** · **equal sharing** of a site cap

# With perfect information: −58% peak

![](../results/figures/final_peak_distributions.png){width=78%}

Median **210 → 86 kW** (95% CI on the reduction: 56.7–58.0%); holds on 296 of 297 days

# What the results say

- **Naive optimizer fails:** deterministic MPC leaves **11.4%** undelivered (it defers charging; early leavers lose)
- **Robust repairs it at a price:** Γ = 0.5 gives **3.7%** unmet for +19 kW of peak
- **Adaptive anticipates arrivals:** −2.3 kW vs deterministic (lower peak on 67% of days). **Adaptive + robust: 110 kW, 3.3%**
- **Similarity weights:** no change (92 kW, 10.5%): two-thirds of cars arrive by 8 am, before the day shows its type
- **Best overall: plan once a day.** Two-stage cap from recent weeks + equal sharing: **91 kW, 4.9%**, better than equal sharing with hindsight caps

# How often to re-plan?

![](../results/figures/final_cadence.png){width=100%}

Hourly re-planning costs 5–13 kW of peak and up to 3 points of unmet energy: late arrivals wait, early departures are missed

# Related work

- ACN-Data and the Adaptive Charging Network: data and a deployed MPC scheduler [Lee et al. 2018–2021]
- Online LPs for EV charging [Caltech 2017]; scenario-based handling of departures [Tucker 2022; Puech 2024]
- Demand-charge stochastic programs [Lee 2020; Chen et al., *OR* 2024]
- **Ours:** deterministic, robust and adaptive formulations *and* re-planning cadences, compared in one causal simulation on 297 real days

# Next steps

- Price uncertainty, charger derating, supply cuts
- Departure scenarios inside the adaptive model
- Validation at Caltech; discrete (MIP) charger signals

\vspace{1em}
Code and data: github.com/Raymode001/ev_charging_opti
