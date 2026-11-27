"""
SYNTHETIC data generator, ONLY for testing the pipeline offline. Writes synthetic.db.
NEVER present results from this as real. Real data goes to data.db via ingest.py.
"""
import math, numpy as np, pandas as pd, sqlite3, os
rng = np.random.default_rng(7)
if os.path.exists("synthetic.db"): os.remove("synthetic.db")
os.environ["BREATH_DB"] = "synthetic.db"
from common import init_db, to_xy, wind_vec_to
c = init_db()
N, DAYS = 18, 21
lat = rng.uniform(28.40, 28.88, N); lon = rng.uniform(76.95, 77.50, N)
for i in range(N): c.execute("INSERT INTO stations VALUES (?,?,?,?)", (i, f"synthetic-{i}", lat[i], lon[i]))
xy = to_xy(lat, lon)
src = to_xy(rng.uniform(28.45, 28.85, 6), rng.uniform(77.0, 77.45, 6)); S = rng.uniform(40, 160, 6)
end = pd.Timestamp.now("UTC").floor("h").tz_localize(None)
idx = pd.date_range(end - pd.Timedelta(days=DAYS), end, freq="h")
d = 300.0
for t in idx:
    d = (d + rng.normal(0, 18)) % 360
    spd = abs(rng.normal(3.5, 1.5))
    c.execute("INSERT INTO wind VALUES (?,?,?)", (str(t), d, spd))
    wv = wind_vec_to(d)
    hod = 1 + 0.35 * math.cos((t.hour + 5.5 - 9) / 24 * 2 * math.pi) + 0.2 * math.cos((t.hour + 5.5 - 21) / 24 * 2 * math.pi)
    for i in range(N):
        v = 45 * hod
        for k in range(6):
            vec = xy[i] - src[k]; dist = np.linalg.norm(vec) + 0.5
            v += S[k] * hod * math.exp(-dist / 12) * (1 + 0.8 * (vec @ wv) / dist)
        v *= math.exp(rng.normal(0, 0.08))
        if rng.random() > 0.05: c.execute("INSERT INTO readings VALUES (?,?,?,?)", (i, str(t), "pm25", float(v)))
c.commit(); print("synthetic.db written")
