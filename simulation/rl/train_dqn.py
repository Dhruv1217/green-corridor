"""Train the shared DQN for the corridor's traffic lights (see corridor_env.py).

    python simulation/rl/train_dqn.py                      # default: 35,000 decisions (about 25 minutes)
    python simulation/rl/train_dqn.py --timesteps 20000    # quick try
    python simulation/rl/train_dqn.py --resume ../models/checkpoints/dqn_corridor_30000_steps.zip
                                                           # carry on from a checkpoint up to --timesteps

Saves simulation/models/dqn_corridor.zip. Then compare it with fixed timers:
    python simulation/rl/evaluate.py
"""
import argparse
import sys
import time
from pathlib import Path

from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import CheckpointCallback
from stable_baselines3.common.vec_env import VecMonitor

from corridor_env import DEFAULT_CFG, CorridorVecEnv

MODELS = Path(__file__).resolve().parents[1] / "models"


def main() -> None:
    ap = argparse.ArgumentParser(description="Train the corridor DQN.")
    ap.add_argument("--timesteps", type=int, default=35_000, help="decisions to train on (all lights together)")
    ap.add_argument("--episode-seconds", type=int, default=3600, help="simulated seconds per episode")
    ap.add_argument("--config", type=Path, default=DEFAULT_CFG)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--resume", type=Path, help="checkpoint to continue training from")
    args = ap.parse_args()

    env = VecMonitor(CorridorVecEnv(args.config, args.episode_seconds, args.seed))
    print(f"Training on {env.num_envs} traffic lights: "
          f"{', '.join(l.junction_id for l in env.venv.lights)}")
    if args.resume:
        model = DQN.load(args.resume, env=env)
        remaining = args.timesteps - model.num_timesteps
        print(f"Resuming from {args.resume} at {model.num_timesteps:,} decisions; {remaining:,} to go")
        if remaining <= 0:
            sys.exit("That checkpoint is already past --timesteps.")
    else:
        model = DQN(
            "MlpPolicy", env, seed=args.seed, verbose=1,
            policy_kwargs={"net_arch": [64, 64]},
            learning_rate=1e-3, buffer_size=50_000, learning_starts=2_000, batch_size=64,
            gamma=0.99, train_freq=1, gradient_steps=2, target_update_interval=1_000,
            exploration_fraction=0.3, exploration_final_eps=0.05,
        )
        remaining = args.timesteps
    MODELS.mkdir(exist_ok=True)
    start = time.time()
    model.learn(remaining, log_interval=1, reset_num_timesteps=not args.resume, callback=CheckpointCallback(
        max(10_000 // env.num_envs, 1), str(MODELS / "checkpoints"), name_prefix="dqn_corridor"))
    model.save(MODELS / "dqn_corridor")
    env.close()
    print(f"Saved {MODELS / 'dqn_corridor.zip'} after {(time.time() - start) / 60:.1f} minutes")


if __name__ == "__main__":
    main()
