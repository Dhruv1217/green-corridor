"""Build the SUMO network for the demo area from OpenStreetMap.

Reads the junctions, demo route and hospital from backend/app/sample_data.py, so the SUMO map
always matches the backend. Run it again after changing those coordinates.

    python simulation/jaipur/build_network.py            # uses the saved OSM download if there is one
    python simulation/jaipur/build_network.py --refresh  # download the roads again
    python simulation/jaipur/build_network.py --osm northern-zone-latest.osm.pbf
                                                         # cut the area out of a downloaded OSM file
                                                         # (.osm.pbf / .osm / .osm.gz; needs: pip install osmium)

Needs SUMO (SUMO_HOME set). Writes, next to this script:
    jaipur.net.xml.gz   road network (left-hand traffic), with a traffic light at each junction
    jaipur.rou.xml      background traffic
    jaipur.corridor.rou.xml  extra traffic through the five junctions (main road busy first, then the side roads)
    jaipur.sumocfg      what to open in SUMO
    links.json          backend junction id -> SUMO traffic light, and the ambulance's route
"""
import argparse
import gzip
import math
import importlib.util
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

if "SUMO_HOME" not in os.environ:
    sys.exit("Set SUMO_HOME to the SUMO install folder first.")
SUMO_HOME = Path(os.environ["SUMO_HOME"])
sys.path.append(str(SUMO_HOME / "tools"))
import sumolib  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OSM = HERE / "jaipur.osm.xml.gz"
NET = HERE / "jaipur.net.xml.gz"
ROU = HERE / "jaipur.rou.xml"
CFG = HERE / "jaipur.sumocfg"
CORRIDOR_ROU = HERE / "jaipur.corridor.rou.xml"
LINKS = HERE / "links.json"

MARGIN_DEG = 0.005          # extra map around the points (~500 m)
SIDE_STREETS_M = 150        # small streets are kept only this close to a junction, so it has its crossing
SIDE_STREETS = ("residential", "living_street", "unclassified", "service")
SNAP_M = 60                 # how far a junction may be from a road crossing
SIM_END_S = 3600
TRAFFIC_PERIOD_S = 1.0      # one new background car every this many seconds
# Extra traffic through each junction, cars per hour per approach: (begin s, end s, main road, side roads).
# The busy direction changes halfway, which fixed-time signals can't follow.
CORRIDOR_DEMAND = [(0, 1800, 500, 150), (1800, SIM_END_S, 200, 400)]
UPSTREAM_M = 300            # the extra cars start about this far before the junction
ROADS = ("motorway|trunk|primary|secondary|tertiary|unclassified|"           # main roads; small residential
         "motorway_link|trunk_link|primary_link|secondary_link|tertiary_link")    # streets are left out
OVERPASS = ["https://overpass-api.de/api/interpreter",                          # tried in this order
            "https://overpass.private.coffee/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]


def bin_path(name: str) -> str:
    p = SUMO_HOME / "bin" / name
    return str(p) if p.exists() or p.with_suffix(".exe").exists() else name


def load_sample_data():
    spec = importlib.util.spec_from_file_location("sample_data", ROOT / "backend" / "app" / "sample_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def download_osm(points, junctions) -> None:
    lats, lngs = [p[0] for p in points], [p[1] for p in points]
    s, w = min(lats) - MARGIN_DEG, min(lngs) - MARGIN_DEG
    n, e = max(lats) + MARGIN_DEG, max(lngs) + MARGIN_DEG
    side = "".join(f'way["highway"~"^({"|".join(SIDE_STREETS)})$"](around:{SIDE_STREETS_M},{j["lat"]},{j["lng"]});'
                   for j in junctions)
    query = (f'[out:xml][timeout:180];(way["highway"~"^({ROADS})$"]({s},{w},{n},{e});{side});(._;>;);out body;')
    print(f"Downloading roads for {s:.4f},{w:.4f} to {n:.4f},{e:.4f} from OpenStreetMap...")
    data = b""
    for url in OVERPASS:
        req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": query}).encode(),
                                     headers={"User-Agent": "green-corridor-sumo-builder"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = r.read()
            if b"<way" in data and data.rstrip().endswith(b"</osm>"):
                break
            print(f"  {url}: incomplete answer, trying the next server")
        except Exception as exc:
            print(f"  {url}: {exc}; trying the next server")
        data = b""
    if not data:
        sys.exit("Could not download the roads from OpenStreetMap; try again later.")
    OSM.write_bytes(gzip.compress(data))
    print(f"  saved {OSM.name} ({len(data) / 1e6:.1f} MB unpacked)")


def _metres(a, b) -> float:
    dlat = math.radians(b[0] - a[0])
    dlng = math.radians(b[1] - a[1]) * math.cos(math.radians(a[0]))
    return 6371000 * math.hypot(dlat, dlng)


def extract_local(path: Path, points, junctions) -> None:
    """Cut the demo area out of a big downloaded OSM file and save it as OSM_FILE."""
    try:
        import osmium
    except ImportError:
        sys.exit("Reading a downloaded OSM file needs pyosmium: pip install osmium")
    from xml.sax.saxutils import quoteattr
    lats, lngs = [p[0] for p in points], [p[1] for p in points]
    s, w = min(lats) - MARGIN_DEG, min(lngs) - MARGIN_DEG
    n, e = max(lats) + MARGIN_DEG, max(lngs) + MARGIN_DEG
    main_roads = set(ROADS.split("|"))

    print(f"Reading {path.name} (a big file takes a few minutes)...")
    print("  1/3 finding points in the area")
    inside = {}
    for node in osmium.FileProcessor(str(path), osmium.osm.NODE):
        loc = node.location
        if loc.valid() and s <= loc.lat <= n and w <= loc.lon <= e:
            inside[node.id] = (loc.lat, loc.lon)
    print(f"  2/3 picking roads ({len(inside):,} points in the area)")
    ways = []
    for way in osmium.FileProcessor(str(path), osmium.osm.WAY).with_filter(osmium.filter.KeyFilter("highway")):
        kind = way.tags.get("highway")
        refs = [r.ref for r in way.nodes]
        here = [inside[r] for r in refs if r in inside]
        if not here:
            continue
        if kind in main_roads or (kind in SIDE_STREETS and any(
                _metres(p, (j["lat"], j["lng"])) <= SIDE_STREETS_M for p in here for j in junctions)):
            ways.append((way.id, refs, dict(way.tags)))
    needed = {r for _, refs, _ in ways for r in refs}
    print(f"  3/3 collecting {len(ways):,} roads")
    out = []
    for node in osmium.FileProcessor(str(path), osmium.osm.NODE):
        if node.id in needed and node.location.valid():
            tags = "".join(f"<tag k={quoteattr(t.k)} v={quoteattr(t.v)}/>" for t in node.tags)
            out.append(f'<node id="{node.id}" lat="{node.location.lat:.7f}" lon="{node.location.lon:.7f}">{tags}</node>'
                       if tags else f'<node id="{node.id}" lat="{node.location.lat:.7f}" lon="{node.location.lon:.7f}"/>')
    for wid, refs, tags in ways:
        out.append(f'<way id="{wid}">' + "".join(f'<nd ref="{r}"/>' for r in refs)
                   + "".join(f"<tag k={quoteattr(k)} v={quoteattr(v)}/>" for k, v in tags.items()) + "</way>")
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<osm version="0.6" generator="build_network.py">\n' \
          + "\n".join(out) + "\n</osm>\n"
    OSM.write_bytes(gzip.compress(xml.encode("utf-8")))
    print(f"  saved {OSM.name} ({len(xml) / 1e6:.1f} MB unpacked)")


def netconvert(tls_nodes: list[str]) -> None:
    cmd = [bin_path("netconvert"), "--osm-files", str(OSM), "-o", str(NET),
           "--lefthand", "true",                      # India drives on the left
           "--geometry.remove", "--roundabouts.guess", "--ramps.guess",
           "--junctions.join", "--tls.guess-signals", "--tls.discard-simple", "--tls.join",
           "--tls.default-type", "static",
           "--keep-edges.by-vclass", "passenger", "--remove-edges.isolated",
           "--output.street-names", "--ignore-errors", "--no-warnings"]
    if tls_nodes:
        cmd += ["--tls.set", ",".join(tls_nodes)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def to_xy(net, lat, lng):
    """lat/lng -> SUMO x/y. Uses pyproj through sumolib if installed, else a built-in UTM formula."""
    try:
        return net.convertLonLat2XY(lng, lat)
    except RuntimeError:
        pass
    proj = net._location["projParameter"]
    zone = int(proj.split("+zone=")[1].split()[0])
    a, f, k0 = 6378137.0, 1 / 298.257223563, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    phi, lam = math.radians(lat), math.radians(lng)
    lam0 = math.radians((zone - 1) * 6 - 180 + 3)
    n = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    t, c = math.tan(phi) ** 2, ep2 * math.cos(phi) ** 2
    A = math.cos(phi) * (lam - lam0)
    m = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi
             - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi)
             - (35 * e2 ** 3 / 3072) * math.sin(6 * phi))
    x = k0 * n * (A + (1 - t + c) * A ** 3 / 6 + (5 - 18 * t + t * t + 72 * c - 58 * ep2) * A ** 5 / 120) + 500000
    y = k0 * (m + n * math.tan(phi) * (A * A / 2 + (5 - t + 9 * c + 4 * c * c) * A ** 4 / 24
                                       + (61 - 58 * t + t * t + 600 * c - 330 * ep2) * A ** 6 / 720))
    ox, oy = net.getLocationOffset()
    return x + ox, y + oy


def nearest_crossing(net, lat, lng):
    """The road crossing (3+ roads) nearest to a point, and its distance in metres."""
    x, y = to_xy(net, lat, lng)
    best = None
    for node in net.getNodes():
        if len(set(node.getIncoming()) | set(node.getOutgoing())) < 3:
            continue
        nx, ny = node.getCoord()
        d = ((nx - x) ** 2 + (ny - y) ** 2) ** 0.5
        if best is None or d < best[1]:
            best = (node, d)
    return best


def nearest_edges(net, lat, lng, k=3):
    x, y = to_xy(net, lat, lng)
    found = sorted(net.getNeighboringEdges(x, y, 300), key=lambda t: t[1])
    return [e for e, _ in found if e.allows("passenger")][:k]


def plan_route(net, start_edges, junction_nodes, end_edges):
    """Cheapest drive start -> J1 -> ... -> J5 -> hospital through each junction node."""
    layers = [start_edges] + [[e for e in n.getOutgoing() if e.allows("passenger")] for n in junction_nodes] + [end_edges]
    best = {e: (0.0, [e]) for e in layers[0]}
    for layer in layers[1:]:
        nxt = {}
        for b in layer:
            for a, (cost, path) in best.items():
                edges, c = net.getShortestPath(a, b, vClass="passenger")
                if edges and (b not in nxt or cost + c < nxt[b][0]):
                    nxt[b] = (cost + c, path + list(edges[1:]))
        if not nxt:
            return None
        best = nxt
    return min(best.values(), key=lambda t: t[0])[1]


def controlling_tls(net, in_edge, out_edge):
    for tls in net.getTrafficLights():
        for in_lane, out_lane, link in tls.getConnections():
            if in_lane.getEdge() == in_edge and out_lane.getEdge() == out_edge:
                return tls, link
    return None, None


def build(sd) -> dict:
    tls_nodes: list[str] = []
    for attempt in (1, 2):
        print(f"Converting roads (pass {attempt})...")
        netconvert(tls_nodes)
        net = sumolib.net.readNet(str(NET))
        nodes = []
        for j in sd.JUNCTIONS:
            node, d = nearest_crossing(net, j["lat"], j["lng"])
            if d > SNAP_M:
                sys.exit(f"{j['id']} ({j['name']}) is {d:.0f} m from the nearest road crossing; check its coordinates.")
            nodes.append((j, node, d))
        route = plan_route(net, nearest_edges(net, *sd.DEMO_ROUTE[0]), [n for _, n, _ in nodes],
                           nearest_edges(net, sd.HOSPITALS[0]["lat"], sd.HOSPITALS[0]["lng"]))
        if not route:
            sys.exit("No drivable route through all the junctions.")
        links, missing = {}, []
        for j, node, d in nodes:
            k = next(i for i, e in enumerate(route) if e.getFromNode() == node and i > 0)
            tls, link = controlling_tls(net, route[k - 1], route[k])
            if tls is None:
                missing.append(node.getID())
                continue
            links[j["id"]] = {"tls": tls.getID(), "route": [route[k - 1].getID(), route[k].getID()],
                              "name": j["name"], "snap_m": round(d)}
        if not missing:
            return {"ambulance_route": [e.getID() for e in route], "junctions": links}
        print(f"  adding traffic lights at {len(missing)} junction(s) without one in OpenStreetMap")
        tls_nodes = sorted(set(tls_nodes) | set(missing))
    sys.exit("Could not put traffic lights on every junction.")


def make_traffic() -> None:
    print("Generating background traffic...")
    trips = HERE / "jaipur.trips.xml"
    subprocess.run([sys.executable, str(SUMO_HOME / "tools" / "randomTrips.py"), "-n", str(NET),
                    "-o", str(trips), "-r", str(ROU), "--end", str(SIM_END_S), "--period", str(TRAFFIC_PERIOD_S),
                    "--fringe-factor", "5", "--min-distance", "300", "--vclass", "passenger",
                    "--validate", "--seed", "42"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    trips.unlink(missing_ok=True)
    for extra in HERE.glob("jaipur.rou.alt.xml"):
        extra.unlink()


def upstream_chain(edge, min_m: float) -> list:
    """edge plus the roads leading into it, back to about min_m metres before its end."""
    chain, total = [edge], edge.getLength()
    while total < min_m:
        preds = [p for p in chain[0].getIncoming() if p.allows("passenger") and p not in chain
                 and p.getFromNode() != chain[0].getToNode()]
        if not preds:
            break
        p = max(preds, key=lambda e: e.getLength())
        chain.insert(0, p)
        total += p.getLength()
    return chain


def make_corridor_traffic(links: dict) -> None:
    print("Adding traffic through the junctions...")
    net = sumolib.net.readNet(str(NET))
    main_road = set(links["ambulance_route"])
    routes, flows = [], []
    for jid, link in links["junctions"].items():
        outs_by_in: dict = {}
        for in_lane, out_lane, _ in net.getTLS(link["tls"]).getConnections():
            i, o = in_lane.getEdge(), out_lane.getEdge()
            if o.getToNode() != i.getFromNode() and o.allows("passenger"):   # no U-turns
                outs_by_in.setdefault(i, set()).add(o)
        for i, outs in outs_by_in.items():
            chain = upstream_chain(i, UPSTREAM_M)
            for o in sorted(outs, key=lambda e: e.getID()):
                rid = f"{jid}_{len(routes)}"
                routes.append(f'    <route id="{rid}" edges="{" ".join(e.getID() for e in chain + [o])}"/>')
                for k, (begin, end, main_rate, side_rate) in enumerate(CORRIDOR_DEMAND):
                    rate = main_rate if i.getID() in main_road else side_rate
                    flows.append((begin, f'    <flow id="{rid}_{k}" route="{rid}" begin="{begin}" end="{end}" '
                                         f'probability="{rate / 3600 / len(outs):.4f}" departLane="best" departSpeed="max"/>'))
    flows.sort(key=lambda f: f[0])
    CORRIDOR_ROU.write_text("<routes>\n" + "\n".join(routes) + "\n" + "\n".join(f for _, f in flows) + "\n</routes>\n")
    print(f"  {len(routes)} routes through the junctions")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the SUMO network for the demo area.")
    ap.add_argument("--refresh", action="store_true", help="download the roads from OpenStreetMap again")
    ap.add_argument("--osm", type=Path, help="use this downloaded OSM file instead of downloading (.osm.pbf, .osm, .osm.gz)")
    args = ap.parse_args()
    sd = load_sample_data()
    points = list(sd.DEMO_ROUTE) + [(h["lat"], h["lng"]) for h in sd.HOSPITALS] + [(j["lat"], j["lng"]) for j in sd.JUNCTIONS]
    if args.osm:
        if not args.osm.exists():
            sys.exit(f"File not found: {args.osm}")
        extract_local(args.osm, points, sd.JUNCTIONS)
    elif args.refresh or not OSM.exists():
        download_osm(points, sd.JUNCTIONS)
    links = build(sd)
    LINKS.write_text(json.dumps(links, indent=2))
    make_traffic()
    make_corridor_traffic(links)
    CFG.write_text(f"""<configuration>
    <input>
        <net-file value="{NET.name}"/>
        <route-files value="{ROU.name},{CORRIDOR_ROU.name}"/>
    </input>
    <time>
        <begin value="0"/>
        <end value="{SIM_END_S}"/>
    </time>
    <processing>
        <time-to-teleport value="120"/>
    </processing>
</configuration>
""")
    net = sumolib.net.readNet(str(NET))
    length = sum(net.getEdge(e).getLength() for e in links["ambulance_route"])
    print(f"\nDone: {len(net.getEdges())} roads, {len(net.getTrafficLights())} traffic lights, "
          f"ambulance route {length / 1000:.1f} km over {len(links['ambulance_route'])} road pieces")
    for jid, l in links["junctions"].items():
        print(f"  {jid} {l['name']}: SUMO light {l['tls']} ({l['snap_m']} m from your point)")
    print(f"Open it with: sumo-gui -c {CFG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
