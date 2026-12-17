"""Settings, read from environment variables (see .env.example)."""
import os

GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")

# Corridor timing (tune these in SUMO)
PRECLEAR_SECONDS = float(os.getenv("PRECLEAR_SECONDS", "40"))   # turn green this long before arrival
MAX_HOLD_SECONDS = float(os.getenv("MAX_HOLD_SECONDS", "90"))   # never hold green longer than this
PASS_MARGIN_M = float(os.getenv("PASS_MARGIN_M", "30"))         # metres past a junction = "passed"
PASS_CONFIRM_READINGS = int(os.getenv("PASS_CONFIRM_READINGS", "2"))
JUNCTION_MATCH_RADIUS_M = float(os.getenv("JUNCTION_MATCH_RADIUS_M", "40"))
OFF_ROUTE_M = float(os.getenv("OFF_ROUTE_M", "100"))             # ignore GPS points further than this from the route
DEFAULT_SPEED_MPS = float(os.getenv("DEFAULT_SPEED_MPS", "8.3"))  # ~30 km/h when GPS has no speed

# Auth: "dev" trusts the X-Role header (for the hackathon); "firebase" verifies ID tokens
AUTH_MODE = os.getenv("AUTH_MODE", "dev")

# SUMO link (person 1 runs SUMO; set to 1 when TraCI is available)
SUMO_ENABLED = os.getenv("SUMO_ENABLED", "0") == "1"
SUMO_PORT = int(os.getenv("SUMO_PORT", "8813"))
