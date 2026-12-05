"""Causal forecasts of each car's departure and energy need, calibrated only on past data.

For a given operating day, everything is estimated from sessions that **ended before the day
started** (an expanding window: no look-ahead). Per car, at plug-in:

    departure  stated_i            driver's first stated departure (fallback: arrival + median dwell
                                   for that arrival hour)
               mu_i, sigma_i       mean / std of that driver's past errors (actual - stated), hours;
                                   site-level values if the driver has < MIN_USER_SESSIONS past ones
    energy     E_f_i   (forecast)  ratio x first requested kWh (ratio = median past delivered/requested);
                                   past mean delivered kWh for drivers without the app
               E_max_i (upper)     first requested kWh (drivers over-ask ~1.6x); past 95th percentile
                                   of delivered kWh without the app

    rate   p_hat_i             the driver's past 90th-percentile charging rate (kWh / charging hours;
                                   >= 3 past sessions), else the past site median of those estimates;
                                   capped at the charger's 6.656 kW. (The car's true rate, used for the
                                   physics and the oracle, comes from acn/rates.py on all data.)

Planning inputs for protection level gamma (None = deterministic, i.e. trust the inputs as given):
    deterministic  departure = stated_i,                       energy = E_f_i
    robust gamma   departure = stated_i + mu_i - gamma*sigma_i, energy = E_f_i + min(gamma,1)(E_max_i - E_f_i)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

MIN_USER_SESSIONS = 5
MIN_RATE_SESSIONS = 3
P_CHARGER_KW = 32 * 208 / 1000


@dataclass
class Calibration:
    ratio: float               # median delivered / first requested (app users)
    noapp_mean: float          # mean delivered kWh, no app
    noapp_q95: float           # 95th pct delivered kWh, no app
    med_dwell_by_hour: pd.Series  # median dwell (Timedelta) by arrival hour
    site_mu: float
    site_sigma: float
    user_mu: pd.Series         # per user (>= MIN_USER_SESSIONS past stated sessions)
    user_sigma: pd.Series
    user_rate: pd.Series       # per user 90th-pct past charging rate, kW (>= MIN_RATE_SESSIONS)
    site_rate: float           # median of user_rate (fallback)

    def rate(self, user_ids: pd.Series) -> np.ndarray:
        """Causal max-rate estimate (kW) for each user ID."""
        return np.minimum(user_ids.map(self.user_rate).fillna(self.site_rate).to_numpy(float), P_CHARGER_KW)


def calibrate(sessions: pd.DataFrame, before: pd.Timestamp) -> Calibration:
    """Statistics from sessions that ended before `before` (tz-aware)."""
    p = sessions[sessions["disconnectTime"] < before]
    app = p[p["kWhRequested_first"] > 0]
    noapp = p[p["kWhRequested_first"].isna()]
    err = (p["disconnectTime"] - p["requestedDeparture_first"]).dt.total_seconds() / 3600
    g = err.groupby(p["userID"]).agg(["count", "mean", "std"])
    g = g[g["count"] >= MIN_USER_SESSIONS]
    dwell = p["disconnectTime"] - p["connectionTime"]
    rate = p["avg_kw_charging"].where(p["charging_h"] > 0).clip(upper=P_CHARGER_KW)
    rg = rate.groupby(p["userID"])
    user_rate = rg.quantile(0.9)[rg.count() >= MIN_RATE_SESSIONS]
    return Calibration(
        ratio=float((app["kWhDelivered"] / app["kWhRequested_first"]).median()),
        noapp_mean=float(noapp["kWhDelivered"].mean()) if len(noapp) else float(p["kWhDelivered"].mean()),
        noapp_q95=float(noapp["kWhDelivered"].quantile(0.95)) if len(noapp) else float(p["kWhDelivered"].quantile(0.95)),
        med_dwell_by_hour=dwell.groupby(p["connectionTime"].dt.hour).median(),
        site_mu=float(err.mean()), site_sigma=float(err.std()),
        user_mu=g["mean"], user_sigma=g["std"],
        user_rate=user_rate,
        site_rate=float(user_rate.median()) if len(user_rate) else float(rate.median()),
    )


@dataclass
class CarForecast:
    """Per-car forecasts aligned with an Instance's session_ids."""
    stated: pd.Series   # tz-aware stated (or fallback) departure
    mu_h: np.ndarray
    sigma_h: np.ndarray
    E_f: np.ndarray
    E_max: np.ndarray
    p_hat: np.ndarray   # causal max-rate estimate, kW

    def plan_inputs(self, gamma: float | None) -> tuple[pd.Series, np.ndarray]:
        """(departure estimate, planned energy) for protection level gamma (None = deterministic)."""
        if gamma is None:
            return self.stated, self.E_f
        dep = self.stated + pd.to_timedelta(self.mu_h - gamma * self.sigma_h, unit="h")
        return dep, self.E_f + min(gamma, 1.0) * (self.E_max - self.E_f)


def car_forecasts(sessions: pd.DataFrame, ids: np.ndarray, cal: Calibration) -> CarForecast:
    s = sessions.set_index("sessionID").loc[ids]
    hour = s["connectionTime"].dt.hour
    fallback = s["connectionTime"] + hour.map(cal.med_dwell_by_hour).fillna(
        cal.med_dwell_by_hour.median())
    stated = s["requestedDeparture_first"].fillna(fallback)
    mu = s["userID"].map(cal.user_mu).fillna(cal.site_mu).to_numpy(float)
    sigma = s["userID"].map(cal.user_sigma).fillna(cal.site_sigma).to_numpy(float)
    req = s["kWhRequested_first"].to_numpy(float)
    app = np.isfinite(req) & (req > 0)
    E_f = np.where(app, cal.ratio * np.nan_to_num(req), cal.noapp_mean)
    E_max = np.where(app, np.nan_to_num(req), cal.noapp_q95)
    return CarForecast(stated, mu, sigma, E_f, np.maximum(E_max, E_f), cal.rate(s["userID"]))
