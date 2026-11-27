"""Shared helpers: DB access, data loading, geometry. DB path via BREATH_DB env var."""
import os, math, sqlite3
from pathlib import Path
import numpy as np
import pandas as pd

def load_env(path=".env"):
    """Tiny .env reader (no dependency). Real environment variables win over the file."""
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
load_env()

DB = os.environ.get("BREATH_DB", "data.db")
OUT = Path("out") / Path(DB).stem          # out/data/ for real data, out/synthetic/ for the test DB
OUT.mkdir(parents=True, exist_ok=True)

def conn():
    return sqlite3.connect(DB)

def init_db():
    c = conn()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS stations(id INTEGER PRIMARY KEY, name TEXT, lat REAL, lon REAL);
    CREATE TABLE IF NOT EXISTS readings(station_id INTEGER, ts TEXT, param TEXT, value REAL,
                                        PRIMARY KEY(station_id, ts, param));
    CREATE TABLE IF NOT EXISTS wind(ts TEXT PRIMARY KEY, dir_from REAL, speed REAL);
    """)
    c.commit()
    return c

def load(param="pm25", min_coverage=0.5):
    """Returns M (hourly ts x station matrix), stations df (indexed by id), wind df (indexed by ts)."""
    c = conn()
    st = pd.read_sql("SELECT * FROM stations", c).set_index("id")
    r = pd.read_sql("SELECT station_id, ts, value FROM readings WHERE param=?", c,
                    params=(param,), parse_dates=["ts"])
    w = pd.read_sql("SELECT * FROM wind", c, parse_dates=["ts"]).set_index("ts").sort_index()
    M = r.pivot_table(index="ts", columns="station_id", values="value").sort_index()
    M = M.resample("1h").mean()
    M = M.loc[:, M.notna().mean() >= min_coverage]          # drop stations that are mostly empty
    st = st.loc[M.columns]
    return M, st, w

def to_xy(lat, lon, lat0=28.6):
    """Flat-earth projection to km (fine at city scale)."""
    return np.column_stack([np.asarray(lon) * 111.32 * math.cos(math.radians(lat0)),
                            np.asarray(lat) * 110.57])

def wind_vec_to(dir_from_deg):
    """Open-Meteo gives the direction wind comes FROM. Return unit vector (east, north) it blows TOWARD."""
    to = math.radians((dir_from_deg + 180.0) % 360.0)
    return np.array([math.sin(to), math.cos(to)])
