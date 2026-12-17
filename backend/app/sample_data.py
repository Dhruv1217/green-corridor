"""Sample junctions and a fixed demo route.

PLACEHOLDER COORDINATES: these points are only roughly inside Jaipur so the map
shows something on day one. Replace them with real signalised junctions
(pick them on Google Maps or OpenStreetMap) and keep the same fields.
`sumo_tls_id` must match the traffic-light id in person 1's SUMO network.
"""

JUNCTIONS = [
    {"id": "J1", "name": "Junction 1 (sample)", "lat": 26.9200, "lng": 75.7900, "sumo_tls_id": "J1"},
    {"id": "J2", "name": "Junction 2 (sample)", "lat": 26.9200, "lng": 75.8000, "sumo_tls_id": "J2"},
    {"id": "J3", "name": "Junction 3 (sample)", "lat": 26.9150, "lng": 75.8050, "sumo_tls_id": "J3"},
    {"id": "J4", "name": "Junction 4 (sample)", "lat": 26.9100, "lng": 75.8100, "sumo_tls_id": "J4"},
    {"id": "J5", "name": "Junction 5 (sample)", "lat": 26.9050, "lng": 75.8100, "sumo_tls_id": "J5"},
    {"id": "J6", "name": "Junction 6 (off route, sample)", "lat": 26.9300, "lng": 75.8200, "sumo_tls_id": "J6"},
]

# Fixed route used when there is no Google API key, or for the offline demo.
DEMO_ROUTE = [
    (26.9200, 75.7800),  # ambulance start
    (26.9200, 75.7900),  # J1
    (26.9200, 75.8000),  # J2
    (26.9150, 75.8050),  # J3
    (26.9100, 75.8100),  # J4
    (26.9050, 75.8100),  # J5
    (26.9000, 75.8100),  # hospital (sample)
]

HOSPITALS = [
    {"id": "H1", "name": "Hospital (sample)", "lat": 26.9000, "lng": 75.8100,
     "handles": ["trauma", "cardiac", "other"]},
]
