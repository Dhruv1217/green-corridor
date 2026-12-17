"""Backend API: trips, corridor logic, live updates. Run: uvicorn app.main:app --reload"""
import asyncio
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from . import sumo_bridge
from .auth import require_role
from .corridor import Corridor
from .models import JunctionOut, LocationUpdate, Point, TripCreate, TripOut
from .routes_api import get_route, nearest_hospital
from .sample_data import JUNCTIONS

@asynccontextmanager
async def lifespan(_app):
    sumo_bridge.connect()
    watchdog = asyncio.create_task(_watchdog())
    yield
    watchdog.cancel()


app = FastAPI(title="Green Corridor Backend", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

DRIVER = require_role("driver", "admin")
CONTROL = require_role("control_room", "admin")
ANY = require_role("driver", "control_room", "admin")

# In-memory store (fine for a 24-hour demo; move to Firestore if time allows)
junction_state: dict[str, str] = {j["id"]: "normal" for j in JUNCTIONS}
trips: dict[str, dict] = {}
sim_tasks: dict[str, asyncio.Task] = {}


# ---------- live updates ----------
class Hub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()

    async def broadcast(self, msg: dict) -> None:
        dead = []
        for ws in self.clients:
            try:
                await ws.send_json(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


hub = Hub()


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    hub.clients.add(ws)
    await ws.send_json({"type": "snapshot", "junctions": _junctions(), "trips": [_trip_out(t).model_dump() for t in trips.values()]})
    try:
        while True:
            await ws.receive_text()  # keep-alive; clients don't need to send anything
    except WebSocketDisconnect:
        hub.clients.discard(ws)


# ---------- helpers ----------
def _junctions() -> list[dict]:
    return [JunctionOut(**{k: j[k] for k in ("id", "name", "lat", "lng")}, state=junction_state[j["id"]]).model_dump() for j in JUNCTIONS]


def _trip_out(t: dict) -> TripOut:
    c: Corridor = t["corridor"]
    pos = t.get("position")
    return TripOut(
        trip_id=t["trip_id"], ambulance_id=t["ambulance_id"], patient_type=t["patient_type"],
        status=t["status"], hospital_id=t["hospital_id"],
        route=[Point(lat=a, lng=b) for a, b in t["route"]], junction_ids=c.junction_ids,
        eta_s=round(c.eta_s, 1) if t["status"] == "active" else None,
        position=Point(lat=pos[0], lng=pos[1]) if pos else None,
    )


def _get_trip(trip_id: str) -> dict:
    if trip_id not in trips:
        raise HTTPException(404, "Trip not found")
    return trips[trip_id]


async def _apply_changes(trip_id: str, changes: list[tuple[str, str]]) -> None:
    tls = {j["id"]: j["sumo_tls_id"] for j in JUNCTIONS}
    for jid, state in changes:
        # Trips share the signals: one stays green until no trip needs it any more.
        needed = any(c.id == jid and c.state == "clearing" for t in trips.values() for c in t["corridor"].junctions)
        if needed != (state == "clearing"):
            continue
        junction_state[jid] = "clearing" if needed else "normal"
        sumo_bridge.apply(tls[jid], state)
        await hub.broadcast({"type": "signal", "trip_id": trip_id, "junction_id": jid, "state": state, "ts": time.time()})


async def _release_expired(now: float) -> None:
    for t in list(trips.values()):
        await _apply_changes(t["trip_id"], t["corridor"].release_expired(now))


async def _watchdog() -> None:
    """Enforce MAX_HOLD_SECONDS even when an ambulance stops sending GPS."""
    while True:
        await asyncio.sleep(1)
        await _release_expired(time.time())


async def _finish(t: dict, status: str) -> None:
    t["status"] = status
    await _apply_changes(t["trip_id"], t["corridor"].release_all())
    task = sim_tasks.pop(t["trip_id"], None)
    if task and task is not asyncio.current_task():
        task.cancel()
    await hub.broadcast({"type": "trip", "trip": _trip_out(t).model_dump()})


async def _handle_location(t: dict, lat: float, lng: float, speed: float | None) -> None:
    t["position"] = (lat, lng)
    if t["status"] != "active":
        return
    c: Corridor = t["corridor"]
    changes = c.update((lat, lng), speed, time.time())
    await _apply_changes(t["trip_id"], changes)
    await hub.broadcast({"type": "location", "trip_id": t["trip_id"], "lat": lat, "lng": lng,
                         "eta_s": round(c.eta_s, 1), "ts": time.time()})
    if c.arrived:
        await _finish(t, "completed")


# ---------- endpoints ----------
@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


@app.get("/health")
def health():
    return {"ok": True, "trips": len(trips)}


@app.get("/junctions", response_model=list[JunctionOut])
def list_junctions(role: str = Depends(ANY)):
    return _junctions()


@app.get("/trips", response_model=list[TripOut])
def list_trips(role: str = Depends(ANY)):
    return [_trip_out(t) for t in trips.values()]


@app.get("/trips/{trip_id}", response_model=TripOut)
def get_trip(trip_id: str, role: str = Depends(ANY)):
    return _trip_out(_get_trip(trip_id))


@app.post("/trips", response_model=TripOut)
async def create_trip(body: TripCreate, role: str = Depends(DRIVER)):
    origin = (body.origin.lat, body.origin.lng)
    if body.destination:
        dest, hospital_id = (body.destination.lat, body.destination.lng), None
    else:
        h = nearest_hospital(origin, body.patient_type)
        dest, hospital_id = (h["lat"], h["lng"]), h["id"]
    route = await get_route(origin, dest)
    corridor = Corridor.build(route, JUNCTIONS)
    trip_id = uuid.uuid4().hex[:8]
    t = {"trip_id": trip_id, "ambulance_id": body.ambulance_id, "patient_type": body.patient_type,
         "status": "active" if body.auto_start else "pending", "hospital_id": hospital_id,
         "route": route, "corridor": corridor, "position": origin}
    trips[trip_id] = t
    await hub.broadcast({"type": "trip", "trip": _trip_out(t).model_dump()})
    return _trip_out(t)


@app.post("/trips/{trip_id}/approve", response_model=TripOut)
async def approve_trip(trip_id: str, role: str = Depends(CONTROL)):
    t = _get_trip(trip_id)
    if t["status"] != "pending":
        raise HTTPException(409, f"Trip is {t['status']}")
    t["status"] = "active"
    await hub.broadcast({"type": "trip", "trip": _trip_out(t).model_dump()})
    return _trip_out(t)


@app.post("/trips/{trip_id}/cancel", response_model=TripOut)
async def cancel_trip(trip_id: str, role: str = Depends(CONTROL)):
    t = _get_trip(trip_id)
    await _finish(t, "cancelled")
    return _trip_out(t)


@app.post("/trips/{trip_id}/location")
async def post_location(trip_id: str, body: LocationUpdate, role: str = Depends(DRIVER)):
    t = _get_trip(trip_id)
    await _handle_location(t, body.lat, body.lng, body.speed_mps)
    return {"ok": True, "status": t["status"], "on_route": t["corridor"].on_route}


@app.post("/trips/{trip_id}/simulate")
async def simulate_trip(trip_id: str, speed_mps: float = 12.0, time_scale: float = 5.0, tick_s: float = 1.0,
                        role: str = Depends(ANY)):
    """Drive a fake ambulance along the route: the offline demo mode.
    speed_mps = the ambulance's pretend speed (12 m/s is about 43 km/h);
    time_scale = fast-forward, so a 6-minute trip plays in about 75 seconds at 5x."""
    t = _get_trip(trip_id)
    if t["status"] == "pending":
        raise HTTPException(409, "Approve the trip first")

    async def run():
        c: Corridor = t["corridor"]
        target = 0.0
        while t["status"] == "active":
            target += speed_mps * tick_s * time_scale
            i = next((k for k, d in enumerate(c.cum) if d >= target), len(c.cum) - 1)
            lat, lng = c.route[i]
            # report the pretend road speed: junctions go green PRECLEAR_SECONDS of *trip* time ahead
            await _handle_location(t, lat, lng, speed_mps)
            await asyncio.sleep(tick_s)

    old = sim_tasks.pop(trip_id, None)
    if old:
        old.cancel()
    sim_tasks[trip_id] = asyncio.create_task(run())
    return {"ok": True, "speed_mps": speed_mps, "time_scale": time_scale}
