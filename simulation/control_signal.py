
import traci

config = "simulation/traffic_signal.sumocfg"

traci.start([
    "sumo",
    "-c", config,
    "--no-step-log", "true"
])

tls_id = "A1"

print("SUMO connected!")
print("Traffic Light:", tls_id)

# Read current phase
current_phase = traci.trafficlight.getPhase(tls_id)

print("Current Phase:", current_phase)
print(
    "Current State:",
    traci.trafficlight.getRedYellowGreenState(tls_id)
)

# Find the active signal program
program_id = traci.trafficlight.getProgram(tls_id)
programs = traci.trafficlight.getAllProgramLogics(tls_id)

phase_count = 0

for program in programs:
    if program.programID == program_id:
        phase_count = len(program.phases)

print("Total Phases:", phase_count)

# Change to the next phase
next_phase = (current_phase + 1) % phase_count

traci.trafficlight.setPhase(tls_id, next_phase)

traci.simulationStep()

print("Changed to Phase:", traci.trafficlight.getPhase(tls_id))
print(
    "New Signal State:",
    traci.trafficlight.getRedYellowGreenState(tls_id)
)

traci.close()

print("Signal control test completed!")
