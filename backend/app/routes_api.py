"""Google Routes API: fastest route with live traffic. Falls back to the demo route."""
import httpx

from . import config
from .geo import LatLng, decode_polyline, haversine_m
from .sample_data import DEMO_ROUTE, HOSPITALS

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"


async def get_route(origin: LatLng, destination: LatLng) -> list[LatLng]:
    """Route as a list of (lat, lng). Uses the demo route if there is no key or the call fails."""
    if not config.GOOGLE_MAPS_API_KEY:
        return list(DEMO_ROUTE)
    body = {
        "origin": {"location": {"latLng": {"latitude": origin[0], "longitude": origin[1]}}},
        "destination": {"location": {"latLng": {"latitude": destination[0], "longitude": destination[1]}}},
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
    }
    headers = {
        "X-Goog-Api-Key": config.GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline",
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(ROUTES_URL, json=body, headers=headers)
            r.raise_for_status()
            encoded = r.json()["routes"][0]["polyline"]["encodedPolyline"]
            return decode_polyline(encoded)
    except Exception as exc:  # keep the demo alive if Google is unreachable
        print(f"[routes_api] falling back to demo route: {exc}")
        return list(DEMO_ROUTE)


def nearest_hospital(origin: LatLng, patient_type: str) -> dict:
    """Straight-line nearest hospital that handles the patient type.
    Upgrade later: Routes API computeRouteMatrix to compare real drive times."""
    suitable = [h for h in HOSPITALS if patient_type in h["handles"]] or HOSPITALS
    return min(suitable, key=lambda h: haversine_m(origin, (h["lat"], h["lng"])))
