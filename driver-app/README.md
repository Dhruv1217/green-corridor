# Ambulance driver app (person 4)

Mobile-sized web page: login, patient type, big "Start emergency trip" button, route and ETA.

Flow, using `docs/CONTRACTS.md`:
1. `POST /trips` with `X-Role: driver` → keep the returned `trip_id`
2. every 2–3 s: `navigator.geolocation` → `POST /trips/{trip_id}/location` with `{lat, lng, speed_mps}`
3. listen on the WebSocket `/ws` for `signal` messages to show "next junction: cleared / clearing"

Phone GPS needs HTTPS (or localhost). For testing on a phone, use an HTTPS tunnel such as ngrok, or deploy to Firebase Hosting.
For the offline demo, call `POST /trips/{trip_id}/simulate` instead of sending real GPS.

YOLO vehicle counting and the PPT also live with person 4; keep large videos out of git (share them on Drive).
