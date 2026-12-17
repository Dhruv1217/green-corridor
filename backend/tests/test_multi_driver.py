"""Several ambulances at once, and GPS points that are not on the route."""
import asyncio
import random
import time

import httpx
import pytest

from app import config, main
from app.corridor import Corridor
from app.geo import nearest_index
from app.sample_data import DEMO_ROUTE, JUNCTIONS

DRIVER, CONTROL = {"X-Role": "driver"}, {"X-Role": "control_room"}
REF = Corridor.build(DEMO_ROUTE, JUNCTIONS)
LENGTH_M = REF.cum[-1]


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_MAPS_API_KEY", "")  # always use the demo route
    main.trips.clear()
    main.junction_state.update({j["id"]: "normal" for j in JUNCTIONS})


def api():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test")


def point_at(m):
    return next((p for p, d in zip(REF.route, REF.cum) if d >= m), REF.route[-1])


async def start_trip(c, ambulance, origin):
    r = await c.post("/trips", headers=DRIVER, json={
        "ambulance_id": ambulance, "origin": {"lat": origin[0], "lng": origin[1]}})
    r = await c.post(f"/trips/{r.json()['trip_id']}/approve", headers=CONTROL)
    assert r.status_code == 200
    return r.json()


async def send_gps(c, trip_id, p):
    r = await c.post(f"/trips/{trip_id}/location", headers=DRIVER,
                     json={"lat": p[0], "lng": p[1], "speed_mps": 12})
    assert r.status_code == 200
    return r.json()


async def green(c):
    js = (await c.get("/junctions", headers=CONTROL)).json()
    return {j["id"] for j in js if j["state"] == "clearing"}


def test_15_origins_from_5_drivers_at_once():
    origins = [point_at(LENGTH_M * k / 16) for k in range(15)]

    async def run():
        async with api() as c:
            return await asyncio.gather(*[start_trip(c, f"AMB-{k % 5 + 1}", o) for k, o in enumerate(origins)])

    trips = asyncio.run(run())
    assert len({t["trip_id"] for t in trips}) == 15
    for t, o in zip(trips, origins):
        assert t["status"] == "active"
        assert (t["position"]["lat"], t["position"]["lng"]) == o


def test_signal_stays_green_until_the_last_of_5_ambulances_passes():
    async def run():
        async with api() as c:
            ids = [(await start_trip(c, f"AMB-{k + 1}", DEMO_ROUTE[0]))["trip_id"] for k in range(5)]
            pos = {i: 800 - 200 * k for k, i in enumerate(ids)}      # driving 200 m apart
            active = set(ids)
            for _ in range(300):
                replies = await asyncio.gather(*[send_gps(c, i, point_at(pos[i])) for i in ids if i in active])
                active = {i for i, r in zip([i for i in ids if i in active], replies) if r["status"] == "active"}
                now_green = await green(c)
                for j in REF.junctions:
                    for i in active:
                        if 0 < j.pos_m - pos[i] < 400:               # pre-clear starts at 40 s * 12 m/s = 480 m
                            assert j.id in now_green, f"{j.id} not green, ambulance {j.pos_m - pos[i]:.0f} m away"
                if not active:
                    break
                for i in active:
                    pos[i] += 60
            assert not active, "every ambulance should arrive"
            assert await green(c) == set()

    asyncio.run(run())


def test_15_points_away_from_the_route_change_nothing():
    rng, points = random.Random(7), []
    while len(points) < 15:
        p = (rng.uniform(26.85, 26.99), rng.uniform(75.70, 75.86))
        if nearest_index(REF.route, p)[1] > 1000:
            points.append(p)

    async def run():
        async with api() as c:
            ids = [(await start_trip(c, f"AMB-{k + 1}", DEMO_ROUTE[0]))["trip_id"] for k in range(5)]
            replies = await asyncio.gather(*[send_gps(c, ids[k % 5], p) for k, p in enumerate(points)])
            assert all(r == {"ok": True, "status": "active", "on_route": False} for r in replies)
            assert await green(c) == set()
            # back on the route: the trip carries on normally
            assert (await send_gps(c, ids[0], point_at(600)))["on_route"]
            assert await green(c) == {"J1"}

    asyncio.run(run())


def test_green_is_released_when_gps_stops():
    async def run():
        async with api() as c:
            t = await start_trip(c, "AMB-1", DEMO_ROUTE[0])
            await send_gps(c, t["trip_id"], point_at(600))
            await main._release_expired(time.time())
            assert await green(c) == {"J1"}
            await main._release_expired(time.time() + config.MAX_HOLD_SECONDS + 1)
            assert await green(c) == set()

    asyncio.run(run())
