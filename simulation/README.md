# Simulation + RL (person 1)

SUMO network, traffic flows, fixed-timer baseline and DQN training live here.

Suggested layout:

```
simulation/
  network/      # .net.xml, .rou.xml, .sumocfg (built from OpenStreetMap with osmWebWizard or netconvert)
  train.py      # sumo-rl / Stable-Baselines3 training
  baseline.py   # fixed-timer run, saves waiting times
  results/      # CSVs for the analytics chart (small files only)
```

## Obeying the green corridor from the backend

Keep your script as the only SUMO client. Inside the simulation loop, check the backend every few steps:

```python
import httpx, traci

BACKEND = "http://<backend-laptop-ip>:8000"
CORRIDOR_PHASE = {"J1": 0, "J2": 2}          # green phase for the ambulance direction, per traffic light
forced = set()

def corridor_override(step):
    if step % 5:                                # every 5 steps is enough
        return
    try:
        js = httpx.get(f"{BACKEND}/junctions", headers={"X-Role": "control_room"}, timeout=0.5).json()
    except Exception:
        return                                  # backend down: RL keeps control (fail-safe)
    for j in js:
        tls = j["id"]                           # same as sumo_tls_id in backend/app/sample_data.py
        if j["state"] == "clearing":
            traci.trafficlight.setPhase(tls, CORRIDOR_PHASE.get(tls, 0))
            forced.add(tls)
        else:
            forced.discard(tls)

# in your loop: call corridor_override(step), and skip the RL action for any tls in `forced`
```

Save the fixed-timer vs RL waiting-time numbers to `results/` as CSV; person 3 charts them.
