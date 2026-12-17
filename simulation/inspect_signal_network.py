import xml.etree.ElementTree as ET

tree = ET.parse("simulation/road_signal.net.xml")
root = tree.getroot()

print("\n--- Junction A1 ---")

for junction in root.findall("junction"):
    if junction.get("id") == "A1":
        print("ID:", junction.get("id"))
        print("Type:", junction.get("type"))

print("\n--- Traffic Light Programs ---")

for tls in root.findall("tlLogic"):
    print("Traffic Light ID:", tls.get("id"))
    print("Program:", tls.get("programID"))
    print("Type:", tls.get("type"))

print("\nInspection completed!")