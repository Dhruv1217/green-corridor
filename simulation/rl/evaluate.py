"""Compare the trained DQN with the normal fixed-time signals on the same traffic.

    python simulation/rl/evaluate.py                   # 1 hour of traffic, 3 different seeds

Writes simulation/results/dqn_vs_fixed.csv (one row per junction) for the dashboard's chart.
Waiting = vehicle-seconds spent stopped on the junction's incoming lanes, summed over the run.
"""
import argparse
import csv
from pathlib import Path

from stable_baselines3 import DQN

from corridor_env import DECISION_S, DEFAULT_CFG, Light, load_links, start_sumo, traci

ROOT = Path(__file__).resolve().parents[1]


def run(cfg: Path, seconds: int, seed: int, model=None) -> dict[str, float]:
    """Total waiting (vehicle-seconds) per junction for one run; fixed timers if model is None."""
    start_sumo(cfg, seed)
    lights = [Light(jid, l["tls"]) for jid, l in load_links(cfg).items()]
    controlled = [l for l in lights if l.controllable] if model else []
    for l in controlled:
        l.reset()
    waiting = {l.junction_id: 0.0 for l in lights}
    while traci.simulation.getTime() < seconds:
        if controlled:
            for l in controlled:
                action, _ = model.predict(l.observe(), deterministic=True)
                l.act(int(action))
        for _ in range(DECISION_S):
            traci.simulationStep()
            for l in controlled:
                l.tick()
            for l in lights:
                waiting[l.junction_id] += l.halting()
    traci.close()
    return waiting


def main() -> None:
    ap = argparse.ArgumentParser(description="DQN vs fixed-time signals.")
    ap.add_argument("--model", type=Path, default=ROOT / "models" / "dqn_corridor.zip")
    ap.add_argument("--config", type=Path, default=DEFAULT_CFG)
    ap.add_argument("--seconds", type=int, default=3600)
    ap.add_argument("--seeds", type=int, nargs="+", default=[101, 102, 103], help="traffic seeds not used in training")
    args = ap.parse_args()

    model = DQN.load(args.model)
    fixed, dqn = {}, {}
    for seed in args.seeds:
        for name, result, m in (("fixed", fixed, None), ("dqn", dqn, model)):
            for jid, w in run(args.config, args.seconds, seed, m).items():
                result[jid] = result.get(jid, 0.0) + w / len(args.seeds)
            print(f"seed {seed}: {name} done")

    out = ROOT / "results" / "dqn_vs_fixed.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["junction", "fixed_wait_veh_s", "dqn_wait_veh_s", "change_percent"])
        print(f"\n{'junction':<10}{'fixed':>12}{'DQN':>12}{'change':>10}")
        for jid in fixed:
            change = (dqn[jid] - fixed[jid]) / fixed[jid] * 100 if fixed[jid] else 0.0
            w.writerow([jid, round(fixed[jid]), round(dqn[jid]), round(change, 1)])
            print(f"{jid:<10}{fixed[jid]:>12,.0f}{dqn[jid]:>12,.0f}{change:>9.1f}%")
        tf, td = sum(fixed.values()), sum(dqn.values())
        w.writerow(["total", round(tf), round(td), round((td - tf) / tf * 100, 1) if tf else 0.0])
        print(f"{'total':<10}{tf:>12,.0f}{td:>12,.0f}{(td - tf) / tf * 100 if tf else 0:>9.1f}%")
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
