"""
Leave-one-out validation: hide each station in turn, estimate it from the others, compare with the real reading.
Alpha (wind strength) is chosen on the first 70% of timestamps and REPORTED on the last 30% (no tuning on test).
Usage: python validate.py [pm25|pm10]
"""
import sys, json
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from common import load, to_xy, wind_vec_to, OUT
from idw import idw

param = sys.argv[1] if len(sys.argv) > 1 else "pm25"
ALPHAS = [0.0, 0.25, 0.5, 0.75, 1.0]
M, st, wind = load(param)
xy = to_xy(st.lat.values, st.lon.values)
ids = list(M.columns)

rows = []   # (ts, station_id, actual, {alpha: pred})
for t, vals in M.iterrows():
    if t not in wind.index: continue
    ok = np.where(vals.notna().values)[0]
    if len(ok) < 5: continue
    wv = wind_vec_to(wind.loc[t, "dir_from"])
    for j in ok:
        rest = ok[ok != j]
        preds = {a: idw(xy[rest], vals.values[rest], xy[j:j+1], 2.0, wv, a)[0] for a in ALPHAS}
        rows.append((t, ids[j], vals.values[j], preds))
if not rows: sys.exit("No usable rows. Check ingestion (need >=5 stations reporting at the same hour, plus wind).")

df = pd.DataFrame([(t, s, a, *[p[al] for al in ALPHAS]) for t, s, a, p in rows],
                  columns=["ts", "station", "actual"] + [f"a{al}" for al in ALPHAS])
if df.ts.nunique() >= 10:
    cut = df.ts.sort_values().iloc[int(len(df) * 0.7)]
    tune, test = df[df.ts < cut], df[df.ts >= cut]
    split_note = "time split: alpha tuned on first 70% of hours, reported on last 30%"
else:   # live-snapshot data: not enough hours yet, so hold out whole stations instead
    sts = sorted(df.station.unique()); test_st = set(sts[::3])
    tune, test = df[~df.station.isin(test_st)], df[df.station.isin(test_st)]
    split_note = "station split (<10 hours collected): alpha tuned on 2/3 of stations, reported on the other 1/3"
print("split:", split_note)

def metrics(d, col):
    e = d[col] - d.actual
    return float(np.sqrt((e ** 2).mean())), float(e.abs().mean())

tune_rmse = {al: metrics(tune, f"a{al}")[0] for al in ALPHAS}
best = min(ALPHAS, key=lambda a: tune_rmse[a])
table = []
for label, col in [("Plain IDW (alpha=0)", "a0.0"), (f"Wind-weighted IDW (alpha={best})", f"a{best}")]:
    r_all, m_all = metrics(df, col); r_t, m_t = metrics(test, col)
    table.append({"method": label, "RMSE_all": r_all, "MAE_all": m_all, "RMSE_test": r_t, "MAE_test": m_t})
res = {"split": split_note, "param": param, "best_alpha": best, "n_predictions": len(df), "n_test": len(test),
       "stations": len(ids), "tune_rmse_by_alpha": tune_rmse, "table": table,
       "mean_actual": float(df.actual.mean())}
json.dump(res, open(OUT / f"validation_{param}.json", "w"), indent=2)

print(f"\n{param.upper()} leave-one-out | {len(ids)} stations | {len(df)} predictions | test = {len(test)}")
print(pd.DataFrame(table).round(2).to_string(index=False))
print("tuning RMSE by alpha:", {k: round(v, 2) for k, v in tune_rmse.items()})
print("mean actual value:", round(df.actual.mean(), 1), "(read RMSE relative to this)")

# per-station error (which stations are hard to estimate? usually edge stations = extrapolation)
per = df.assign(e=lambda d: (d[f"a{best}"] - d.actual).abs()).groupby("station").e.mean().round(1)
per.to_csv(OUT / f"per_station_mae_{param}.csv")
print("worst stations (MAE):", per.sort_values(ascending=False).head(3).to_dict())

fig, ax = plt.subplots(1, 2, figsize=(10, 4.5), sharex=True, sharey=True)
for a_, col, ttl in [(ax[0], "a0.0", "Plain IDW"), (ax[1], f"a{best}", f"Wind-weighted (alpha={best})")]:
    a_.scatter(test.actual, test[col], s=6, alpha=0.4)
    lim = [0, max(test.actual.max(), test[col].max())]; a_.plot(lim, lim, "r--", lw=1)
    a_.set_title(f"{ttl}\nRMSE={metrics(test, col)[0]:.1f}"); a_.set_xlabel("Actual (ug/m3)")
ax[0].set_ylabel("Estimated (ug/m3)"); plt.tight_layout()
plt.savefig(OUT / f"loo_scatter_{param}.png", dpi=150)
