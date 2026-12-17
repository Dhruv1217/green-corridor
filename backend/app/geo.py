"""Distance helpers and Google encoded-polyline decoding."""
import math

LatLng = tuple[float, float]


def haversine_m(a: LatLng, b: LatLng) -> float:
    """Straight-line distance in metres between two (lat, lng) points."""
    r = 6371000.0
    lat1, lng1 = map(math.radians, a)
    lat2, lng2 = map(math.radians, b)
    dlat, dlng = lat2 - lat1, lng2 - lng1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def densify(route: list[LatLng], step_m: float = 10.0) -> list[LatLng]:
    """Add points so no two are more than step_m apart (makes snapping accurate)."""
    out: list[LatLng] = [route[0]]
    for a, b in zip(route, route[1:]):
        n = max(1, int(haversine_m(a, b) // step_m))
        for i in range(1, n + 1):
            t = i / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def cumulative_m(route: list[LatLng]) -> list[float]:
    """Distance along the route at each point."""
    acc = [0.0]
    for a, b in zip(route, route[1:]):
        acc.append(acc[-1] + haversine_m(a, b))
    return acc


def nearest_index(route: list[LatLng], p: LatLng) -> tuple[int, float]:
    """Index of the route point closest to p, and the distance to it in metres."""
    best_i, best_d = 0, float("inf")
    for i, q in enumerate(route):
        d = haversine_m(p, q)
        if d < best_d:
            best_i, best_d = i, d
    return best_i, best_d


def decode_polyline(encoded: str) -> list[LatLng]:
    """Decode a Google encoded polyline (as returned by the Routes API)."""
    points, index, lat, lng = [], 0, 0, 0
    while index < len(encoded):
        for is_lng in (False, True):
            shift, result = 0, 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if is_lng:
                lng += delta
            else:
                lat += delta
        points.append((lat / 1e5, lng / 1e5))
    return points
