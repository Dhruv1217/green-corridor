"""Link between the backend and SUMO: forces green for the ambulance in the simulation.

Runs SUMO and, while it runs, asks the backend which junctions are `clearing`
(GET /junctions). For each linked junction:
  clearing -> the SUMO traffic light switches to the green phase for the ambulance's
              direction (through yellow first if another direction has green) and holds it
  normal   -> the hold ends and the light carries on with its normal program
If the backend can't be reached, every forced light is released (fail-safe).

It also puts an ambulance into SUMO when the first linked junction starts clearing,
and prints how long it waited at red when it leaves the network.

Which SUMO lights belong to which backend junctions comes from links.json next to the
SUMO config (made by jaipur/build_network.py); without one, LINKS below is used.

Run from the project root, with the backend running:
    python simulation/corridor_bridge.py --gui
Options: --backend http://<ip>:8000   --speed 10 (match /simulate's time_scale)   --no-ambulance
         --config simulation/traffic_signal.sumocfg (person 1's test grid instead of Jaipur)
"""
import argparse
import json
import os
import sys
import time
import urllib.request

if "SUMO_HOME" in os.environ:
    sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci  # noqa: E402  (comes with SUMO, or: pip install traci)

HERE = os.path.dirname(os.path.abspath(__file__))

# Used when the SUMO config has no links.json next to it (person 1's test grid).
# Backend junction id -> SUMO traffic light, and the road the ambulance takes through it.
# The green phase is found from the route, so only these need to change with the network.
LINKS = {
    "J1": {"tls": "A1", "route": ["B3A1", "A1B1"]},  # west -> east through A1
}

HOLD_S = 10_000  # how long a forced green lasts if nothing ends it; renewed while clearing
RETRY_S = 3      # real seconds between tries while the backend is unreachable, so SUMO doesn't stall


def fetch_states(backend: str) -> dict[str, str] | None:
    """{junction_id: state} from the backend, or None if it can't be reached."""
    req = urllib.request.Request(f"{backend}/junctions", headers={"X-Role": "control_room"})
    try:
        with urllib.request.urlopen(req, timeout=0.5) as r:
            return {j["id"]: j["state"] for j in json.load(r)}
    except Exception:
        return None


def green_phase_for(tls: str, route: list[str]) -> tuple[int, list[str]]:
    """(phase index giving green on the route's turn, the signal state of every phase)."""
    links = traci.trafficlight.getControlledLinks(tls)
    idx = next((i for i, l in enumerate(links)
                if l and l[0][0].rsplit("_", 1)[0] == route[0] and l[0][1].rsplit("_", 1)[0] == route[1]), None)
    if idx is None:
        sys.exit(f"Traffic light {tls} does not control the turn {route[0]} -> {route[1]}")
    logic = next(p for p in traci.trafficlight.getAllProgramLogics(tls)
                 if p.programID == traci.trafficlight.getProgram(tls))
    for wanted in ("G", "g"):   # prefer a protected green; a permissive one if that's all there is
        for k, phase in enumerate(logic.phases):
            if phase.state[idx] == wanted:
                return k, [ph.state for ph in logic.phases]
    sys.exit(f"No phase of {tls} gives green to {route[0]} -> {route[1]}")


class Light:
    def __init__(self, junction_id: str, tls: str, route: list[str]):
        self.junction_id, self.tls, self.route = junction_id, tls, route
        self.green, self.phases = green_phase_for(tls, route)
        self.forced = False

    def force(self) -> None:
        cur = traci.trafficlight.getPhase(self.tls)
        state = traci.trafficlight.getRedYellowGreenState(self.tls)
        if cur == self.green:
            traci.trafficlight.setPhaseDuration(self.tls, HOLD_S)   # hold the green
        elif "y" not in state.lower():
            # another direction has green: end it through its yellow phase if there is one
            nxt = (cur + 1) % len(self.phases)
            traci.trafficlight.setPhase(self.tls, nxt if "y" in self.phases[nxt].lower() else self.green)
        # in a yellow phase: let it finish, the next call moves on
        if not self.forced:
            print(f"[{traci.simulation.getTime():6.0f}s] {self.junction_id} -> {self.tls}: green for ambulance")
        self.forced = True

    def release(self) -> None:
        if self.forced:
            if traci.trafficlight.getPhase(self.tls) == self.green:
                traci.trafficlight.setPhaseDuration(self.tls, 0)    # end the hold; normal cycle resumes
            print(f"[{traci.simulation.getTime():6.0f}s] {self.junction_id} -> {self.tls}: released")
        self.forced = False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", default="http://127.0.0.1:8000")
    jaipur = os.path.join(HERE, "jaipur", "jaipur.sumocfg")
    ap.add_argument("--config", default=jaipur if os.path.exists(jaipur) else os.path.join(HERE, "traffic_signal.sumocfg"))
    ap.add_argument("--gui", action="store_true", help="open sumo-gui instead of running headless")
    ap.add_argument("--speed", type=float, default=1.0, help="simulated seconds per real second (0 = as fast as possible)")
    ap.add_argument("--poll", type=float, default=1.0, help="simulated seconds between backend checks")
    ap.add_argument("--end", type=float, default=None, help="stop at this simulation time (default: the config's end)")
    ap.add_argument("--no-ambulance", action="store_true", help="don't add an ambulance vehicle to SUMO")
    args = ap.parse_args()

    exe = "sumo-gui" if args.gui else "sumo"
    if "SUMO_HOME" in os.environ and os.path.isdir(os.path.join(os.environ["SUMO_HOME"], "bin")):
        exe = os.path.join(os.environ["SUMO_HOME"], "bin", exe)
    cmd = [exe, "-c", args.config, "--no-step-log", "true"]
    if args.gui:
        cmd += ["--start", "true"]
    if args.end:
        cmd += ["--end", str(args.end)]
    try:
        traci.start(cmd)
    except FileNotFoundError:
        sys.exit(f"Could not find {exe}. Install SUMO and set SUMO_HOME to its folder (or add its bin folder to PATH).")
    links_file = os.path.join(os.path.dirname(os.path.abspath(args.config)), "links.json")
    if os.path.exists(links_file):
        with open(links_file, encoding="utf-8") as f:
            data = json.load(f)
        links, ambulance_route = data["junctions"], data["ambulance_route"]
    else:
        links = LINKS
        ambulance_route = next(iter(LINKS.values()))["route"]
    lights = [Light(jid, cfg["tls"], cfg["route"]) for jid, cfg in links.items()]
    first = lights[0]   # the ambulance enters SUMO when this junction starts clearing
    for l in lights:
        print(f"Linked {l.junction_id} -> SUMO {l.tls}, green phase {l.green} for {' -> '.join(l.route)}")
    traci.vehicletype.copy("DEFAULT_VEHTYPE", "ambulance")
    traci.vehicletype.setVehicleClass("ambulance", "emergency")
    traci.vehicletype.setShapeClass("ambulance", "emergency")
    traci.vehicletype.setColor("ambulance", (255, 0, 0, 255))

    step = traci.simulation.getDeltaT()
    next_poll, backend_ok, ambulances, waited, retry_at = 0.0, None, 0, {}, 0.0
    wall_start = time.monotonic()
    try:
        while traci.simulation.getMinExpectedNumber() > 0 or any(l.forced for l in lights):
            now = traci.simulation.getTime()
            if now >= next_poll:
                next_poll = now + args.poll
                states = fetch_states(args.backend) if time.monotonic() >= retry_at else None
                if states is None and time.monotonic() >= retry_at:
                    retry_at = time.monotonic() + RETRY_S
                if (states is not None) != backend_ok:
                    backend_ok = states is not None
                    print(f"[{now:6.0f}s] backend {'connected' if backend_ok else 'unreachable: signals released'} ({args.backend})")
                for l in lights:
                    if states and states.get(l.junction_id) == "clearing":
                        if l is first and not l.forced and not args.no_ambulance:
                            ambulances += 1
                            vid = f"ambulance{ambulances}"
                            traci.route.add(f"{vid}_route", ambulance_route[ambulance_route.index(l.route[0]):])
                            traci.vehicle.add(vid, f"{vid}_route", typeID="ambulance", departSpeed="max")
                            waited[vid] = 0.0
                        l.force()
                    else:
                        l.release()
            traci.simulationStep()
            present = set(traci.vehicle.getIDList())
            for vid in list(waited):
                if vid in present:
                    if traci.vehicle.getSpeed(vid) < 0.1:
                        waited[vid] += step
                elif vid in traci.simulation.getArrivedIDList():
                    print(f"[{traci.simulation.getTime():6.0f}s] {vid} left the network, waited {waited.pop(vid):.0f}s at red")
            if args.speed > 0:
                time.sleep(max(0.0, wall_start + traci.simulation.getTime() / args.speed - time.monotonic()))
            if args.end and traci.simulation.getTime() >= args.end:
                break
        for l in lights:
            l.release()
        traci.close()
        print("Simulation finished.")
    except traci.exceptions.FatalTraCIError:
        print("SUMO closed (end time reached or window closed).")
    except KeyboardInterrupt:
        traci.close()
        print("Stopped.")


if __name__ == "__main__":
    main()
