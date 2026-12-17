
import xml.etree.ElementTree as ET
import os

net_file = os.path.join("simulation", "road.net.xml")

tree = ET.parse(net_file)
root = tree.getroot()

print("\n--- Junctions ---")

for junction in root.findall("junction"):
    print(
        "ID:", junction.get("id"),
        "| Type:", junction.get("type"),
        "| Incoming Edges:", junction.get("incLanes")
    )

print("\n--- Traffic Light Programs ---")

for tls in root.findall("tlLogic"):
    print(
        "Traffic Light ID:", tls.get("id"),
        "| Program:", tls.get("programID"),
        "| Type:", tls.get("type")
    )

print("\n--- Inspection Complete ---")
