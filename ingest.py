"""
Pull real data: OpenAQ v3 (PM2.5/PM10 hourly, CPCB stations) + Open-Meteo wind -> SQLite.
Usage:  export OPENAQ_API_KEY=xxxx ;  python ingest.py --days 14
Get a free key at https://explore.openaq.org/register
"""
import os, sys, time, argparse, datetime as dt
import requests
from common import init_db

KEY = os.environ.get("OPENAQ_API_KEY")
BASE = "https://api.openaq.org/v3"
BBOX = "76.85,28.35,77.65,28.95"          # minLon,minLat,maxLon,maxLat  (Delhi-NCR core)
WIND_POINT = (28.6139, 77.2090)           # one wind series for the whole city (stated assumption)
WANT = {"pm25", "pm10"}

def get(path, **params):
    for i in range(6):
        r = requests.get(BASE + path, headers={"X-API-Key": KEY}, params=params, timeout=40)
        if r.status_code == 429:
            time.sleep(8 * (i + 1)); continue
        r.raise_for_status()
        time.sleep(1.1)                    # stay under the free rate limit (~60/min)
        return r.json()
    raise RuntimeError("rate limited too long")

def fetch_stations():
    out, page = [], 1
    while True:
        j = get("/locations", bbox=BBOX, limit=1000, page=page)
        res = j.get("results", [])
        out += res
        if len(res) < 1000: break
        page += 1
    return out

def iso(ts):  # normalise to naive UTC string
    return ts.replace("T", " ").replace("Z", "")[:19]

def main(days):
    if not KEY: sys.exit("Set OPENAQ_API_KEY first.")
    c = init_db()
    now = dt.datetime.now(dt.timezone.utc)
    t_from = (now - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    t_to = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    locs = fetch_stations()
    print(f"{len(locs)} locations in bbox")
    n_rows = 0
    for L in locs:
        sensors = [s for s in L.get("sensors", []) if s["parameter"]["name"] in WANT]
        if not sensors: continue
        c.execute("INSERT OR REPLACE INTO stations VALUES (?,?,?,?)",
                  (L["id"], L.get("name"), L["coordinates"]["latitude"], L["coordinates"]["longitude"]))
        for s in sensors:
            param = s["parameter"]["name"]
            page = 1
            while True:
                j = get(f"/sensors/{s['id']}/hours", datetime_from=t_from, datetime_to=t_to,
                        limit=1000, page=page)
                res = j.get("results", [])
                for row in res:
                    try:
                        v = row["value"]; ts = iso(row["period"]["datetimeFrom"]["utc"])
                    except (KeyError, TypeError):
                        print("Unexpected row schema, check the API response:", row); sys.exit(1)
                    if v is None or v <= 0 or v > 1500: continue      # sensor faults
                    c.execute("INSERT OR REPLACE INTO readings VALUES (?,?,?,?)", (L["id"], ts, param, v))
                    n_rows += 1
                if len(res) < 1000: break
                page += 1
        c.commit()
        print(f"  {L.get('name')}: ok")
    print("readings stored:", n_rows)

    # wind: Open-Meteo forecast endpoint supports past_days (free, no key)
    r = requests.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": WIND_POINT[0], "longitude": WIND_POINT[1],
        "hourly": "wind_speed_10m,wind_direction_10m", "past_days": min(days, 92),
        "forecast_days": 1, "timezone": "UTC"}, timeout=40)
    r.raise_for_status()
    h = r.json()["hourly"]
    for ts, sp, d in zip(h["time"], h["wind_speed_10m"], h["wind_direction_10m"]):
        if sp is None or d is None: continue
        c.execute("INSERT OR REPLACE INTO wind VALUES (?,?,?)", (ts.replace("T", " ") + ":00", d, sp))
    c.commit()
    print("wind rows stored")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--days", type=int, default=14)
    main(ap.parse_args().days)
