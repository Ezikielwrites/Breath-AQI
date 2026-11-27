"""
3h / 6h forecast per station: linear trend on last 6 hours + time-of-day adjustment.
Compared against the persistence baseline ("same as now") using rolling origins over the last 72 hours.
Usage: python forecast.py [pm25|pm10]
"""
import sys, json
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from common import load, OUT

HORIZONS = [3, 6]
METHODS = ["persistence", "persistence+hod", "linear", "linear+hod"]

def hod_profile(hist):
    """Average deviation from the daily mean for each hour of day (rush-hour pattern). hist = past data only."""
    h = hist.dropna()
    if len(h) < 48: return np.zeros(24)
    resid = h - h.groupby(h.index.date).transform("mean")
    prof = resid.groupby(resid.index.hour).mean().reindex(range(24)).fillna(0.0)
    return prof.values

def predict(y, t0, H):
    """y: hourly Series; use only data up to and including t0. Returns dict method -> forecast (or None)."""
    recent = y.loc[t0 - pd.Timedelta(hours=5): t0].dropna()
    if len(recent) < 4 or pd.isna(y.get(t0)): return None
    x = (recent.index - t0).total_seconds().values / 3600.0
    slope, icpt = np.polyfit(x, recent.values, 1)
    now = y[t0]
    prof = hod_profile(y.loc[t0 - pd.Timedelta(days=7): t0])
    adj = prof[(t0 + pd.Timedelta(hours=H)).hour] - prof[t0.hour]
    cap = 2 * recent.max()
    clip = lambda v: float(np.clip(v, 0, cap))
    lin = icpt + slope * H
    return {"persistence": now, "persistence+hod": clip(now + adj),
            "linear": clip(lin), "linear+hod": clip(lin + adj)}

if __name__ == "__main__":
    param = sys.argv[1] if len(sys.argv) > 1 else "pm25"
    M, st, wind = load(param)
    if M.empty:
        sys.exit(f"No forecast rows: 0 hours of {param} data available. Check ingestion.")
    T = M.index[-1]
    origins = M.index[(M.index <= T - pd.Timedelta(hours=max(HORIZONS))) & (M.index > T - pd.Timedelta(hours=72 + max(HORIZONS)))]
    recs = []
    for sid in M.columns:
        y = M[sid]
        for t0 in origins:
            for H in HORIZONS:
                actual = y.get(t0 + pd.Timedelta(hours=H))
                if pd.isna(actual): continue
                p = predict(y, t0, H)
                if p is None: continue
                for m in METHODS: recs.append((sid, t0, H, m, p[m], actual))
    df = pd.DataFrame(recs, columns=["station", "t0", "H", "method", "pred", "actual"])
    if df.empty:
        hours = int(M.notna().any(axis=1).sum())
        sys.exit(f"No forecast rows: {hours} hours of {param} data available; need >= ~10 days of history. Check ingestion.")
    df["err"] = df.pred - df.actual
    tab = df.groupby(["H", "method"]).err.agg(RMSE=lambda e: np.sqrt((e ** 2).mean()), MAE=lambda e: e.abs().mean()).round(2)
    print(f"\n{param.upper()} forecast evaluation ({df.station.nunique()} stations, {len(df)//len(METHODS)//len(HORIZONS)} cases per cell)")
    print(tab.to_string())
    best = {int(H): tab.loc[H].RMSE.idxmin() for H in HORIZONS}
    print("best method by RMSE:", best)
    json.dump({"param": param, "best": best, "table": tab.reset_index().to_dict("records")},
              open(OUT / f"forecast_eval_{param}.json", "w"), indent=2)

    # predicted-vs-actual plot for the best-covered station, 3h horizon
    s = df[(df.H == 3)].station.value_counts().index[0]
    d = df[(df.station == s) & (df.H == 3)]
    plt.figure(figsize=(10, 4))
    a = d[d.method == "persistence"].set_index("t0").actual
    plt.plot(a.index + pd.Timedelta(hours=3), a.values, "k", label="actual")
    for m in ["persistence", best[3]]:
        p = d[d.method == m].set_index("t0").pred
        plt.plot(p.index + pd.Timedelta(hours=3), p.values, label=f"{m} (3h ahead)")
    plt.legend(); plt.title(f"Station {s}: 3-hour-ahead forecast vs actual"); plt.ylabel("ug/m3"); plt.tight_layout()
    plt.savefig(OUT / f"forecast_plot_{param}.png", dpi=150)
