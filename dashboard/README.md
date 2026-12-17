# Control room dashboard (person 3)

React app: live Google Map, junction markers, active corridors panel, approve/cancel, analytics chart.

Start it here, for example:

```bash
npm create vite@latest . -- --template react
npm install
npm install @vis.gl/react-google-maps
```

Put the browser Maps key in `dashboard/.env.local` as `VITE_GOOGLE_MAPS_API_KEY=...` (git ignores it).

Talk to the backend exactly as in `docs/CONTRACTS.md`:
- open a WebSocket to `ws://<backend-ip>:8000/ws` and redraw on `snapshot`, `trip`, `location`, `signal` messages
- send `X-Role: control_room` on every REST call
- use fake data first (copy the JSON examples from CONTRACTS.md) until the backend is reachable
