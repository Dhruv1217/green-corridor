# Green Corridor: Adaptive AI Traffic Signals + Ambulance Router

Reinforcement-learning traffic lights that adjust phase timings from live queue density,
and automated green corridors that clear the route ahead of an ambulance.
A control room dashboard (police HQ) and an ambulance driver app share one backend.

## Who owns what

| Folder | Owner | What |
| --- | --- | --- |
| `simulation/` | Person 1 | SUMO network, fixed-timer baseline, DQN training |
| `backend/` | Person 2 | FastAPI, roles, junction table, corridor logic, WebSockets |
| `dashboard/` | Person 3 | Control room screen, live map, analytics |
| `driver-app/` | Person 4 | Driver page, GPS, YOLO demo, PPT |
| `docs/` | Everyone | `CONTRACTS.md` = the API every part follows |

## Run the backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env             # add GOOGLE_MAPS_API_KEY (optional; demo route works without it)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
pytest -q                           # tests
```

Open `http://localhost:8000/docs` to try every endpoint.
On the hackathon Wi-Fi, teammates use `http://<your-laptop-ip>:8000`.

Quick demo without any frontend (in `/docs` or with curl):
1. `POST /trips` with header `X-Role: driver` and body `{"ambulance_id": "AMB-01", "patient_type": "trauma", "origin": {"lat": 26.9449, "lng": 75.7379}}`
2. `POST /trips/{trip_id}/approve` with `X-Role: control_room`
3. `POST /trips/{trip_id}/simulate?speed_mps=12&time_scale=10`
4. `GET /junctions`: junctions switch to `clearing` one by one, then back to `normal`

## Team Git workflow (24-hour version)

- `main` must always run. Nobody pushes broken code to it.
- Each person works on a branch: `sim`, `backend`, `dashboard`, `driver`.
- Commit small and often; merge into `main` every 2–3 hours through a pull request (one teammate glances at it).
- Stay inside your own folder; `docs/CONTRACTS.md` changes are announced to the whole team first.
- Never commit `.env`, API keys or Firebase service-account files (`.gitignore` blocks the usual names).

```bash
git checkout -b backend             # once
git add -A && git commit -m "Junction table for demo area"
git push -u origin backend          # then open a Pull Request on GitHub
git pull origin main                # bring in teammates' merged work
```
