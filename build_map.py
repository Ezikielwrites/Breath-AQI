"""
Precompute the app data: 24 observed hours + 6 forecast hours on a grid -> out/<db>/data.js + index.html.
Run validate.py and forecast.py first for each parameter (this reads their best alpha / best forecast method / error numbers).
Usage: python build_map.py pm25 [pm10]
"""
import sys, json, shutil
import numpy as np, pandas as pd
from common import load, to_xy, wind_vec_to, OUT
from idw import idw
from forecast import predict

# SRM University Delhi-NCR, Rai, Sonipat. APPROXIMATE: right-click the campus in Google Maps and paste exact values.
HOME = {"name": "SRM University, Rai", "lat": 28.81, "lon": 77.10}
IST = pd.Timedelta(hours=5, minutes=30)

def build(param):
    M, st, wind = load(param)
    try:   val = json.load(open(OUT / f"validation_{param}.json"))
    except FileNotFoundError: val = {}
    try:   fev = json.load(open(OUT / f"forecast_eval_{param}.json"))
    except FileNotFoundError: fev = {}
    alpha = val.get("best_alpha", 0.0)
    method = {int(k): v for k, v in fev.get("best", {"3": "linear+hod", "6": "linear+hod"}).items()}

    ids = list(M.columns); xy = to_xy(st.lat.values, st.lon.values)
    pad = 0.05
    lat0, lat1 = st.lat.min() - pad, st.lat.max() + pad
    lon0, lon1 = st.lon.min() - pad, st.lon.max() + pad
    NX = NY = 60
    glat = np.linspace(lat1, lat0, NY); glon = np.linspace(lon0, lon1, NX)       # row 0 = north
    GLON, GLAT = np.meshgrid(glon, glat); gxy = to_xy(GLAT.ravel(), GLON.ravel())

    wind_f = wind.reindex(M.index.union(wind.index)).sort_index().ffill()
    valid_t = M.index[M.notna().sum(axis=1) >= max(5, int(0.5 * len(ids)))]
    T = valid_t[-1]
    obs_t = [t for t in M.index if T - pd.Timedelta(hours=23) <= t <= T]

    frames, st_vals = [], {s: [] for s in ids}
    def add(t, kind, vals, dir_from, tag=""):
        ok = ~np.isnan(vals)
        if ok.sum() < 3: return
        g = idw(xy[ok], vals[ok], gxy, 2.0, wind_vec_to(dir_from), alpha)
        local = t + IST
        frames.append({"label": local.strftime("%a %d %b · %I:%M %p IST") + tag, "short": local.strftime("%I %p").lstrip("0"),
                       "kind": kind, "values": [round(float(v), 1) for v in g]})
        for k, s in enumerate(ids): st_vals[s].append(None if np.isnan(vals[k]) else round(float(vals[k]), 1))

    for t in obs_t:
        add(t, "observed", M.loc[t].values.astype(float), wind_f.loc[t, "dir_from"])
    for H in range(1, 7):
        v = np.full(len(ids), np.nan)
        for k, s in enumerate(ids):
            p = predict(M[s], T, H)
            if p is not None: v[k] = p[method[3 if H <= 3 else 6]]
        add(T + pd.Timedelta(hours=H), "forecast", v, wind_f.loc[T, "dir_from"], f" · forecast +{H}h")

    acc = {}
    if val: acc["idw_rmse"] = round(val["table"][1]["RMSE_test"], 1)
    if fev:
        row = [r for r in fev["table"] if r["H"] == 3 and r["method"] == method[3]]
        if row: acc["fc_rmse3"] = round(row[0]["RMSE"], 1); acc["fc_method"] = method[3]
    return {"param": param, "alpha": alpha, "forecast_method": method, "home": HOME, "acc": acc,
            "grid": {"lat0": lat0, "lat1": lat1, "lon0": lon0, "lon1": lon1, "nx": NX, "ny": NY},
            "frames": frames,
            "stations": [{"id": int(s), "name": str(st.loc[s, "name"]), "lat": float(st.loc[s, "lat"]),
                          "lon": float(st.loc[s, "lon"]), "vals": st_vals[s]} for s in ids]}

out = {}
for p in (sys.argv[1:] or ["pm25"]):
    try: out[p] = build(p); print(p, "ok:", len(out[p]["frames"]), "frames, acc", out[p]["acc"])
    except Exception as e: print(f"skip {p}: {e}")
if not out: sys.exit("nothing built")
(OUT / "data.js").write_text("window.BREATH = " + json.dumps(out) + ";")
shutil.copy("app_template.html", OUT / "index.html")
print("Wrote", OUT / "index.html", "(open it in a browser)")
