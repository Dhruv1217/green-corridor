# Data contracts (agree in hour 0, change only together)

Base URL in development: `http://<backend-laptop-ip>:8000`
Interactive API docs (try every call in the browser): `http://<backend-laptop-ip>:8000/docs`

## Login header

During the hackathon (`AUTH_MODE=dev`) every request sends a role header:

```
X-Role: driver          # ambulance driver app (person 4)
X-Role: control_room    # dashboard (person 3)
```

With `AUTH_MODE=firebase`, send `Authorization: Bearer <Firebase ID token>` instead; the role comes from the token.

## Objects

**Junction**
```json
{"id": "J1", "name": "Junction 1", "lat": 26.92, "lng": 75.79, "state": "normal"}
```
`state` is `normal` or `clearing` (forced green for an ambulance).

**Trip**
```json
{
  "trip_id": "a1b2c3d4",
  "ambulance_id": "RJ14-AMB-01",
  "patient_type": "trauma | cardiac | other",
  "status": "pending | active | completed | cancelled",
  "hospital_id": "H1",
  "route": [{"lat": 26.92, "lng": 75.78}, ...],
  "junction_ids": ["J1", "J2"],
  "eta_s": 312.5,
  "position": {"lat": 26.92, "lng": 75.785}
}
```

## REST endpoints

| Method | Path | Who | Body / notes |
| --- | --- | --- | --- |
| GET | `/health` | anyone | check the server is up |
| GET | `/junctions` | all roles | list with current state |
| GET | `/trips` | all roles | all trips |
| GET | `/trips/{id}` | all roles | one trip |
| POST | `/trips` | driver | `{"ambulance_id", "patient_type", "origin": {"lat","lng"}, "destination"?: {...}, "auto_start"?: false}`. No destination = nearest suitable hospital |
| POST | `/trips/{id}/approve` | control_room | pending → active |
| POST | `/trips/{id}/cancel` | control_room | releases all green signals |
| POST | `/trips/{id}/location` | driver | `{"lat", "lng", "speed_mps"?}` every 2–3 s. Reply has `on_route`: `false` = point is over 100 m from the route, so it is ignored for signals and ETA |
| POST | `/trips/{id}/simulate?speed_mps=12&time_scale=5` | any | fake ambulance drives the route (offline demo) |

## Live updates: WebSocket `/ws`

Connect once; the server pushes JSON messages:

```json
{"type": "snapshot", "junctions": [...], "trips": [...]}
{"type": "trip",     "trip": {...}}
{"type": "location", "trip_id": "a1b2c3d4", "lat": 26.92, "lng": 75.79, "eta_s": 300.1, "ts": 1766000000.0}
{"type": "signal",   "trip_id": "a1b2c3d4", "junction_id": "J1", "state": "clearing | released", "ts": 1766000000.0}
```

Dashboard rule: show a junction green while its last `signal` message is `clearing`; back to normal on `released`.
If several ambulances need the same junction, `released` is sent only when the last one no longer needs it.

## SUMO link (person 1 ↔ person 2)

**Recommended (simple): the RL script asks the backend.** Person 1's script stays the only SUMO client. Every few simulation steps it calls `GET /junctions`; for any junction in `clearing` it forces the corridor phase instead of using the RL action. See `simulation/README.md` for the snippet. The backend keeps `SUMO_ENABLED=0`.

- Each junction has a `sumo_tls_id` in `backend/app/sample_data.py`; it must equal the traffic-light id in the SUMO network.
- Agree which phase index is green for the ambulance's direction at each junction.

**Advanced (only if time allows): backend as a second TraCI client.** Start SUMO with `--num-clients 2`, set `SUMO_ENABLED=1`. Every client must call `simulationStep()` or SUMO waits forever, so the backend would also need a stepping loop. Skip this in a 24-hour build.
