
import os
import sys
import traci

sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))

config = os.path.abspath("simulation/traffic.sumocfg")

print("Starting SUMO...", flush=True)

try:
    traci.start([
        "sumo-gui",
        "-c", config,
        "--delay", "300"
    ])

    print("TraCI connected!", flush=True)

    for step in range(100):
        traci.simulationStep()

        sim_time = traci.simulation.getTime()
        vehicles = traci.vehicle.getIDList()

        if step % 10 == 0:
            print(
                f"Step: {step} | "
                f"Time: {sim_time} | "
                f"Vehicles: {len(vehicles)}",
                flush=True
            )

    print("100 steps completed!", flush=True)

except traci.exceptions.FatalTraCIError as e:
    print("SUMO connection lost:", e, flush=True)

finally:
    try:
        traci.close()
    except Exception:
        pass

    print("Controller finished.", flush=True)
