
import os
import sys
import xml.etree.ElementTree as ET
import traci

sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))

# Read junction coordinates from network XML
tree = ET.parse("simulation/road_signal.net.xml")
root = tree.getroot()

print("\n--- Junction Coordinates ---")

for junction in root.findall("junction"):
    if junction.get("id") == "A1":
        print("Junction ID:", junction.get("id"))
        print("X Coordinate:", junction.get("x"))
        print("Y Coordinate:", junction.get("y"))

# Start SUMO
config = os.path.abspath("simulation/traffic_signal.sumocfg")

traci.start([
    "sumo",
    "-c", config,
    "--no-step-log", "true"
])

print("\n--- Traffic Metrics ---")

# Track vehicles and waiting time
vehicle_ids = set()
waiting_seconds = {}

while traci.simulation.getTime() < 600:
    traci.simulationStep()

    current_ids = traci.vehicle.getIDList()

    for vehicle_id in current_ids:
        vehicle_ids.add(vehicle_id)

        speed = traci.vehicle.getSpeed(vehicle_id)

        if speed < 0.1:
            waiting_seconds[vehicle_id] = (
                waiting_seconds.get(vehicle_id, 0) + 1
            )

traci.close()

total_vehicles = len(vehicle_ids)

total_waiting = sum(waiting_seconds.values())

average_waiting = (
    total_waiting / total_vehicles
    if total_vehicles > 0 else 0
)

print("Total Vehicles Observed:", total_vehicles)
print("Total Waiting Time:", total_waiting, "seconds")
print("Average Waiting Time:", round(average_waiting, 2), "seconds/vehicle")

print("\nMetrics collection completed!")
