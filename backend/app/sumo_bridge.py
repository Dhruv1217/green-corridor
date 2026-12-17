"""Link to person 1's SUMO simulation through TraCI.

Off by default (SUMO_ENABLED=0): the backend then just logs signal changes,
so the dashboard demo works without SUMO running.

Agree with person 1:
  * the traffic-light id of each junction (sample_data.JUNCTIONS[*]["sumo_tls_id"])
  * which phase index gives green in the ambulance's direction (CORRIDOR_PHASE)
"""
from . import config

CORRIDOR_PHASE: dict[str, int] = {}   # e.g. {"J1": 0, "J2": 2}; missing = phase 0

_traci = None


def connect() -> None:
    global _traci
    if not config.SUMO_ENABLED:
        return
    try:
        import traci  # installed with SUMO (pip install traci)
        traci.init(port=config.SUMO_PORT)
        traci.setOrder(2)  # person 1's RL script is client 1 (SUMO started with --num-clients 2)
        _traci = traci
        print(f"[sumo] connected on port {config.SUMO_PORT}")
    except Exception as exc:
        print(f"[sumo] not connected, continuing without SUMO: {exc}")


def apply(tls_id: str, state: str) -> None:
    """Push a corridor state to one SUMO traffic light."""
    if _traci is None:
        print(f"[sumo:off] {tls_id} -> {state}")
        return
    try:
        if state == "clearing":
            _traci.trafficlight.setPhase(tls_id, CORRIDOR_PHASE.get(tls_id, 0))
            _traci.trafficlight.setPhaseDuration(tls_id, config.MAX_HOLD_SECONDS)
        elif state == "released":
            _traci.trafficlight.setPhaseDuration(tls_id, 0)  # end the hold; RL/default resumes
    except Exception as exc:
        print(f"[sumo] could not set {tls_id}: {exc}")
