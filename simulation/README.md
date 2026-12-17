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

## Green corridor: linking SUMO to the backend

`corridor_bridge.py` runs SUMO and asks the backend every simulated second which junctions are
`clearing`. For each linked junction it turns the SUMO light green for the ambulance's direction
(through yellow first if another direction has green), holds it, and lets the normal cycle resume
once the junction is back to `normal`. If the backend can't be reached, every forced light is
released. It also adds a red ambulance to SUMO and prints how long it waited at red.

Run from the project root, with the backend running and SUMO installed (`SUMO_HOME` set):

```bash
pip install traci                                # or use the one in $SUMO_HOME/tools
python simulation/corridor_bridge.py --gui --speed 10
```

Then start a trip and call `POST /trips/{trip_id}/simulate?speed_mps=12&time_scale=10`.
Keep `--speed` equal to `time_scale` so SUMO runs at the same pace as the trip.
Other options: `--backend http://<backend-ip>:8000`, `--no-ambulance`, `--end <seconds>`.

By default it opens the Jaipur map in `jaipur/` (below) and links all five junctions using
`jaipur/links.json`. To use the small test grid instead, add `--config simulation/traffic_signal.sumocfg`;
its link (`J1` -> `A1`, west to east) is in `LINKS` at the top of the script.

## Jaipur map (`jaipur/`)

`jaipur/build_network.py` builds a SUMO network of the real roads around the junctions, route and
hospital in `backend/app/sample_data.py`, from OpenStreetMap. It drives on the left, puts a traffic
light on each of the five junctions, plans the ambulance's route along real roads through them,
and adds background traffic.

```bash
python simulation/jaipur/build_network.py            # needs SUMO_HOME; downloads the roads the first time
sumo-gui -c simulation/jaipur/jaipur.sumocfg         # just look at it
```

Run it again whenever the coordinates in `sample_data.py` change (add `--refresh` to download the
roads again). It writes `jaipur.net.xml.gz`, `jaipur.rou.xml`, `jaipur.sumocfg` and `links.json`.
Only main roads are included (no small residential streets) to keep the map light.

## DQN traffic lights (`rl/`)

One shared DQN controls the corridor's traffic lights in the Jaipur map (J1, J3, J4 and J5; J2 is a
merge with a single green phase, so there is nothing to switch). Every 5 simulated seconds each light
either keeps its green or switches to the next one (always through yellow), with a 10 s minimum
green. It is rewarded for reducing the waiting time of the cars on its incoming lanes. All other
traffic lights keep their normal timers.

```bash
python -m venv simulation/.venv
simulation/.venv/Scripts/python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
simulation/.venv/Scripts/python -m pip install -r simulation/requirements.txt
cd simulation/rl
../.venv/Scripts/python train_dqn.py                       # 35,000 decisions, about 25 minutes; saves ../models/dqn_corridor.zip
../.venv/Scripts/python evaluate.py                       # DQN vs fixed timers -> ../results/dqn_vs_fixed.csv
```

On Windows, if `import torch` fails with "DLL load failed", PyTorch needs a newer Visual C++ runtime
than the computer has. Either install the latest "Microsoft Visual C++ Redistributable (x64)", or copy
`vcruntime140_threads.dll` and `msvcp140_atomic_wait.dll` from `simulation/.venv/` (put there by the
`msvc-runtime` package) into `simulation/.venv/Lib/site-packages/torch/lib/`.

`results/dqn_vs_fixed.csv` has, per junction, the total waiting (vehicle-seconds stopped on its incoming
lanes) with fixed timers and with the DQN, averaged over three traffic seeds not used in training.
Person 3 charts it.
