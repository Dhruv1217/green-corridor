
import os
import sys

sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))

import traci

config = os.path.abspath("simulation/traffic.sumocfg")

print("Starting SUMO...", flush=True)

traci.start([
    "sumo",
    "-c", config,
    "--end", "20"
])

print("\nSUMO connected successfully!")

# Find traffic lights
tls_ids = traci.trafficlight.getIDList()

print("\nTraffic Light IDs:", tls_ids)

for tls_id in tls_ids:
    print("\nTraffic Light:", tls_id)

    lanes = traci.trafficlight.getControlledLanes(tls_id)
    print("Controlled Lanes:", lanes)

    state = traci.trafficlight.getRedYellowGreenState(tls_id)
    print("Current Signal State:", state)

traci.close()

print("\nInspection completed!")
