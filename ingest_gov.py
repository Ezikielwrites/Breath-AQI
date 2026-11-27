"""
Live CPCB data via data.gov.in ("Real time Air Quality Index from various locations") -> same SQLite DB the rest of the pipeline uses.
The feed is a CURRENT snapshot, so history only exists if you keep running this. Run it every hour (--loop) from now on.

  1. Get a free key at data.gov.in (My Account -> API key). Put it in .env:   DATA_GOV_API_KEY=your_key   (never commit .env)
  2. python ingest_gov.py              # one pull
     python ingest_gov.py --loop 60    # pull every 60 minutes until you stop it (Ctrl+C)
If rows come back without latitude/longitude, the script writes station_coords_needed.csv. Fill lat,lon (Google Maps)
into station_coords.csv (columns: station,lat,lon) and run again.
"""
import os, sys, time, csv, zlib, argparse
import requests, pandas as pd
from common import init_db

KEY = os.environ.get("DATA_GOV_API_KEY")
URL = "https://api.data.gov.in/resource/3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69"
POLL = {"PM2.5": "pm25", "PM10": "pm10"}
BBOX = (76.75, 28.30, 77.75, 29.10)                    # min_lon, min_lat, max_lon, max_lat  (Delhi-NCR incl. Sonipat)
NCR_CITIES = {"delhi", "new delhi", "noida", "greater noida", "ghaziabad", "gurugram", "gurgaon", "faridabad",
              "sonipat", "sonepat", "bahadurgarh", "jhajjar", "rohtak", "panipat", "bhiwadi", "meerut", "bulandshahr"}
WIND_POINT = (28.6139, 77.2090)                        # one city-wide wind series (stated assumption)
COORDS_CSV, NEEDED_CSV = "station_coords.csv", "station_coords_needed.csv"

def num(x):
    try:
        v = float(x); return v if v == v else None
    except (TypeError, ValueError):
        return None

def fetch(pollutant):
    out, offset = [], 0
    while True:
        for attempt in range(5):
            r = requests.get(URL, params={"api-key": KEY, "format": "json", "limit": 500, "offset": offset,
                                          "filters[pollutant_id]": pollutant}, timeout=40)
            if r.status_code == 429: time.sleep(8 * (attempt + 1)); continue
            r.raise_for_status(); break
        recs = r.json().get("records", []); out += recs
        if len(recs) < 500: return out
        offset += 500; time.sleep(1)

def parse_rows(rows, lookup):
    keep, missing = [], set()
    for r in rows:
        city = str(r.get("city", "")).replace("_", " ").lower()
        state = str(r.get("state", "")).replace("_", " ").lower()
        name = str(r.get("station", "")).strip(); p = POLL.get(str(r.get("pollutant_id", "")).strip())
        v = num(r.get("pollutant_avg"))
        if not name or p is None or v is None or v <= 0 or v > 1500: continue
        lat, lon = num(r.get("latitude")), num(r.get("longitude"))
        if lat is None or lon is None: lat, lon = lookup.get(name, (None, None))
        if lat is None:
            if city in NCR_CITIES or "delhi" in state: missing.add(name)
            continue
        if not (BBOX[0] <= lon <= BBOX[2] and BBOX[1] <= lat <= BBOX[3]): continue
        try:   # feed time is IST; store UTC, floored to the hour
            ts = (pd.to_datetime(r["last_update"], format="%d-%m-%Y %H:%M:%S") - pd.Timedelta(hours=5, minutes=30)).floor("h")
        except Exception: continue
        keep.append((name, lat, lon, p, v, ts.strftime("%Y-%m-%d %H:%M:%S")))
    return keep, missing

def load_lookup():
    if not os.path.exists(COORDS_CSV): return {}
    with open(COORDS_CSV, encoding="utf-8") as f:
        return {row["station"].strip(): (num(row["lat"]), num(row["lon"])) for row in csv.DictReader(f)}

def pull_wind(c):
    r = requests.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": WIND_POINT[0], "longitude": WIND_POINT[1], "hourly": "wind_speed_10m,wind_direction_10m",
        "past_days": 3, "forecast_days": 1, "timezone": "UTC"}, timeout=40)
    r.raise_for_status(); h = r.json()["hourly"]
    for ts, sp, d in zip(h["time"], h["wind_speed_10m"], h["wind_direction_10m"]):
        if sp is not None and d is not None:
            c.execute("INSERT OR REPLACE INTO wind VALUES (?,?,?)", (ts.replace("T", " ") + ":00", d, sp))

def run_once():
    c = init_db(); lookup = load_lookup(); allmissing = set(); n = 0; stations = set()
    for pol in POLL:
        keep, missing = parse_rows(fetch(pol), lookup); allmissing |= missing
        for name, lat, lon, p, v, ts in keep:
            sid = zlib.crc32(name.encode()) & 0x7FFFFFFF
            c.execute("INSERT OR REPLACE INTO stations VALUES (?,?,?,?)", (sid, name, lat, lon))
            c.execute("INSERT OR REPLACE INTO readings VALUES (?,?,?,?)", (sid, ts, p, v)); n += 1; stations.add(name)
    c.commit(); pull_wind(c); c.commit()
    print(f"stored {n} readings from {len(stations)} stations (+wind)")
    if allmissing:
        with open(NEEDED_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["station", "lat", "lon"]); [w.writerow([s, "", ""]) for s in sorted(allmissing)]
        print(f"{len(allmissing)} NCR stations had no coordinates -> fill {NEEDED_CSV}, save as {COORDS_CSV}, rerun")
    if not stations: print("No usable stations. Check the key, and whether the feed returns latitude/longitude.")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--loop", type=int, default=0, help="repeat every N minutes")
    a = ap.parse_args()
    if not KEY: sys.exit("Set DATA_GOV_API_KEY (in .env or your shell).")
    while True:
        try: run_once()
        except Exception as e: print("pull failed:", e)
        if not a.loop: break
        time.sleep(a.loop * 60)
