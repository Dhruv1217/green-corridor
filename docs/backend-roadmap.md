# Backend + corridor logic roadmap (person 2)

The starter backend already runs: trips, roles, junction matching, pre-clearing,
hold-and-release, fail-safe release, WebSocket updates and simulation mode, with tests passing.
Your 24 hours go into making it real, connecting the team, and keeping the demo safe.

## Hour 0–2: Setup and contracts
- [ ] Create the GitHub repo, push this starter, invite the team (see README)
- [ ] Walk the team through `docs/CONTRACTS.md` (10 minutes); change anything they object to now, not later
- [ ] Run the backend on your laptop: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`
- [ ] Share your laptop's IP so persons 3 and 4 can hit `http://<ip>:8000/docs`
- [ ] Create the Google Maps API key; enable **Routes API**; restrict the key

**Done when:** everyone can open `/docs` from their own laptop.

## Hour 2–10: API, junction table, fixed route (your table)
- [ ] Pick the demo area in Jaipur with person 1 (the same area as the SUMO network)
- [ ] Replace the sample junctions in `app/sample_data.py` with 5–10 real signalised junctions (lat/lng from Google Maps); set `sumo_tls_id` to person 1's ids
- [ ] Replace `DEMO_ROUTE` with a real fixed route through them, and the hospital with a real one
- [ ] Add the key to `backend/.env`; test that `POST /trips` returns a real Routes API route; check junctions still match (adjust `JUNCTION_MATCH_RADIUS_M` if a junction is missed)
- [ ] Run `pytest -q` after every change to the corridor logic (update the expected junction list in the tests)
- [ ] Help person 3 get WebSocket messages on the map, and person 4 post locations

**Checkpoint at hour 10:** driver starts a trip → control room approves → simulated ambulance moves → junctions turn green one by one on the dashboard → trip completes.

## Hour 10–18: Pre-clearing, hold/release, SUMO link (your table)
- [ ] Tune `PRECLEAR_SECONDS` with person 1: watch the queue ahead drain in SUMO; try 30, 40, 45
- [ ] Give person 1 the snippet in `simulation/README.md`; confirm green-phase index for each junction
- [ ] Test the fail-safes: stop sending GPS mid-trip (green must release after `MAX_HOLD_SECONDS`); cancel a trip (all greens release)
- [ ] Test real phone GPS once (through an HTTPS tunnel); if it is too jumpy, raise `PASS_MARGIN_M`
- [ ] Optional if ahead: `AUTH_MODE=firebase` with role claims; Routes API route matrix for nearest hospital; a `/stats` endpoint with trip times for the analytics chart

**Checkpoint at hour 18: feature freeze.**

## Hour 18–24: Stabilise and demo
- [ ] Fix only bugs; no new features
- [ ] Keep simulation mode working as the guaranteed demo path (`/simulate?speed_mps=12&time_scale=5`)
- [ ] Write 3 lines for the PPT: how junctions are matched, how pre-clearing timing works, how the fail-safe works
- [ ] Rehearse answers: "How would this work on real signals?" and "What if GPS or the network fails?"

## If you fall behind
| At | Cut |
| --- | --- |
| Hour 10 | Keep the sample route; skip the Routes API key |
| Hour 14 | Skip the SUMO link; show SUMO separately and the corridor on the dashboard |
| Hour 18 | Skip Firebase auth; stay on `AUTH_MODE=dev` for the demo |
