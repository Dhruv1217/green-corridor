"""Demo junctions, route and hospital (Jaipur).

Signal and hospital coordinates were picked by hand on Google Maps.
The ambulance start is a PLACEHOLDER about 900 m before Signal 1: replace it with a real one.
The route joins the points with straight lines; add the bends of the road to
DEMO_ROUTE to make the ambulance follow the streets on the map.
`sumo_tls_id` must match the traffic-light id in person 1's SUMO network.
"""

JUNCTIONS = [
    {"id": "J1", "name": "Traffic Signal 1", "lat": 26.943823, "lng": 75.746950, "sumo_tls_id": "J1"},
    {"id": "J2", "name": "Traffic Signal 2", "lat": 26.940060, "lng": 75.777561, "sumo_tls_id": "J2"},
    {"id": "J3", "name": "Traffic Signal 3", "lat": 26.939102, "lng": 75.786208, "sumo_tls_id": "J3"},
    {"id": "J4", "name": "Traffic Signal 4", "lat": 26.919411, "lng": 75.797064, "sumo_tls_id": "J4"},
    {"id": "J5", "name": "Traffic Signal 5", "lat": 26.916640, "lng": 75.817249, "sumo_tls_id": "J5"},
]

# Fixed route used when there is no Google API key, or for the offline demo.
DEMO_ROUTE = [
    (26.944900, 75.737900),  # ambulance start (placeholder)
    (26.943823, 75.746950),  # J1
    (26.940060, 75.777561),  # J2
    (26.939102, 75.786208),  # J3
    (26.919411, 75.797064),  # J4
    (26.916640, 75.817249),  # J5
    (26.905668, 75.814878),  # hospital
]

HOSPITALS = [
    {"id": "H1", "name": "Hospital", "lat": 26.905668, "lng": 75.814878,
     "handles": ["trauma", "cardiac", "other"]},
]
