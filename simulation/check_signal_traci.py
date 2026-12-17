import traci

config = "simulation/traffic_signal.sumocfg"

traci.start([
    "sumo",
    "-c", config,
    "--no-step-log",
    "true"
])

print("SUMO connected through TraCI!")

tls_ids = traci.trafficlight.getIDList()
print("Traffic Light IDs:", tls_ids)

for tls_id in tls_ids:
    print("Signal:", tls_id)
    print("Current State:", traci.trafficlight.getRedYellowGreenState(tls_id))

traci.close()
print("Test completed!")