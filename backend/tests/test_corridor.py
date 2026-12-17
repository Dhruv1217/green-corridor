"""Run: cd backend && pytest -q"""
from fastapi.testclient import TestClient

from app.corridor import Corridor
from app.main import app
from app.sample_data import DEMO_ROUTE, JUNCTIONS


def test_matches_only_junctions_on_route():
    off_route = {"id": "J6", "lat": 26.9300, "lng": 75.8200}
    c = Corridor.build(DEMO_ROUTE, JUNCTIONS + [off_route])
    assert c.junction_ids == ["J1", "J2", "J3", "J4", "J5"]  # J6 is off the route


def test_junctions_go_green_in_order_and_release():
    c = Corridor.build(DEMO_ROUTE, JUNCTIONS)
    seen, now = [], 0.0
    for p in c.route[::3]:           # walk the route
        now += 1.0
        seen += c.update(p, 15.0, now)
    seen += c.update(c.route[-1], 15.0, now + 1)
    greens = [j for j, s in seen if s == "clearing"]
    released = [j for j, s in seen if s == "released"]
    assert greens == ["J1", "J2", "J3", "J4", "J5"]
    assert set(released) == set(greens)
    assert c.arrived


def test_green_never_held_past_max(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "MAX_HOLD_SECONDS", 5)
    c = Corridor.build(DEMO_ROUTE, JUNCTIONS)
    start = c.route[0]
    c.update(start, 1.0, 0.0)                     # crawl: nothing green yet far away
    j1 = c.junctions[0]
    near = c.route[c.cum.index(next(d for d in c.cum if d >= j1.pos_m - 20))]
    assert ("J1", "clearing") in c.update(near, 5.0, 1.0)
    assert ("J1", "released") in c.update(near, 5.0, 10.0)  # stuck ambulance: fail-safe release


def test_api_roles_and_trip_flow():
    client = TestClient(app)
    driver, control = {"X-Role": "driver"}, {"X-Role": "control_room"}
    r = client.post("/trips", json={"ambulance_id": "RJ14-AMB-01", "patient_type": "cardiac",
                                    "origin": {"lat": 26.9449, "lng": 75.7379}}, headers=driver)
    assert r.status_code == 200
    trip = r.json()
    assert trip["status"] == "pending" and trip["hospital_id"] == "H1"
    # a driver cannot approve
    assert client.post(f"/trips/{trip['trip_id']}/approve", headers=driver).status_code == 403
    assert client.post(f"/trips/{trip['trip_id']}/approve", headers=control).json()["status"] == "active"
    r = client.post(f"/trips/{trip['trip_id']}/location", json={"lat": 26.9440, "lng": 75.7455, "speed_mps": 10},
                    headers=driver)
    assert r.json()["ok"]
    js = {j["id"]: j["state"] for j in client.get("/junctions", headers=control).json()}
    assert js["J1"] == "clearing"
    assert client.post(f"/trips/{trip['trip_id']}/cancel", headers=control).json()["status"] == "cancelled"
    js = {j["id"]: j["state"] for j in client.get("/junctions", headers=control).json()}
    assert js["J1"] == "normal"
