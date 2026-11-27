# Things to fill in before running / pushing

## 1. Keys (go in `.env`, never in code)
- [ ] `DATA_GOV_API_KEY`: data.gov.in -> register -> My Account -> API key
- [ ] (optional, only if you use `ingest.py`) `OPENAQ_API_KEY`: https://explore.openaq.org/register  -> add line `OPENAQ_API_KEY=...` to `.env`

## 2. Values to edit in code
- [ ] `build_map.py` -> `HOME`: exact SRM University, Rai coordinates (right-click campus in Google Maps). Current values are approximate.
- [ ] `station_coords.csv`: only if `ingest_gov.py` creates `station_coords_needed.csv` (feed rows without lat/lon). Fill lat,lon, save as `station_coords.csv`.

## 3. Collect data
- [ ] `python ingest_gov.py` once. Confirm "stored N readings from M stations" (want M of about 10 or more).
- [ ] Keep `python ingest_gov.py --loop 60` running to build history.

## 4. Produce results
- [ ] `validate.py pm25`, `forecast.py pm25`, `build_map.py pm25` (repeat with pm10 if available)
- [ ] Copy the real RMSE/MAE numbers into README.md (Results tables) and your report/deck
- [ ] Screenshots of `out/data/index.html` (phone width and desktop)

## 5. Before `git push`
- [ ] `git status`: `.env` and `*.db` must NOT be listed
- [ ] `git ls-files | grep -i -E "env|\.db"` prints only `.env.example`
- [ ] `grep -rn -i "api-key\|api_key" .` shows variable names only, no real key
- [ ] Don't commit college documents with personal details (synopsis, deck, PRD) unless you checked them
- [ ] Decide whether to commit `out/data/` (safe: no keys) so the app can be hosted on GitHub Pages
