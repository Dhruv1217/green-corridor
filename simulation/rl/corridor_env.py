"""SUMO environment for training one shared DQN on the corridor's traffic lights.

Every linked traffic light (links.json: J1..J5) is one agent. All agents share one SUMO run
and one policy, which Stable-Baselines3 sees as a vectorised environment with one "env" per
traffic light. Every DECISION_S simulated seconds each light chooses:
    0 = keep the current green      1 = switch to the next green (through yellow/red first)
A green is kept for at least MIN_GREEN_S. The reward is the drop in total waiting time of the
cars on the light's incoming lanes. Every other traffic light keeps its normal fixed program.
"""
import json
import os
import sys
from pathlib import Path

import gymnasium as gym
import numpy as np
from stable_baselines3.common.vec_env import VecEnv


def find_sumo_home() -> str:
    if os.environ.get("SUMO_HOME"):
        return os.environ["SUMO_HOME"]
    try:
        import sumo  # the eclipse-sumo pip package
        return sumo.SUMO_HOME
    except ImportError:
        sys.exit("SUMO not found: install SUMO and set SUMO_HOME, or pip install eclipse-sumo")


SUMO_HOME = find_sumo_home()
sys.path.append(os.path.join(SUMO_HOME, "tools"))
import traci  # noqa: E402

HERE = Path(__file__).resolve().parent
DEFAULT_CFG = HERE.parent / "jaipur" / "jaipur.sumocfg"

DECISION_S = 5          # simulated seconds between decisions
MIN_GREEN_S = 10        # a green lasts at least this long
MAX_GREENS = 6          # observation size limits (padded / cut to these)
MAX_LANES = 16
OBS_SIZE = MAX_GREENS + 2 + 2 * MAX_LANES
HOLD = 1_000_000        # we time the phases ourselves, so SUMO never ends them


class Light:
    """One controlled traffic light: its phases, lanes and where it is in its cycle."""

    def __init__(self, junction_id: str, tls: str):
        self.junction_id, self.tls = junction_id, tls
        logic = next(p for p in traci.trafficlight.getAllProgramLogics(tls)
                     if p.programID == traci.trafficlight.getProgram(tls))
        self.phases = [(p.state, p.duration) for p in logic.phases]
        self.greens = [i for i, (s, _) in enumerate(self.phases)
                       if "y" not in s.lower() and any(c in "Gg" for c in s)]
        self.lanes = list(dict.fromkeys(traci.trafficlight.getControlledLanes(tls)))
        self.capacity = [max(1.0, traci.lane.getLength(l) / 7.5) for l in self.lanes]
        self.controllable = len(self.greens) >= 2

    def reset(self) -> None:
        self.green = 0                  # position in self.greens
        self.since = 0.0                # seconds since the current green started
        self.pending: list[list] = []   # [phase index, seconds left] still to run before the next green
        self.last_wait = 0.0
        if self.controllable:
            traci.trafficlight.setPhase(self.tls, self.greens[0])
            traci.trafficlight.setPhaseDuration(self.tls, HOLD)

    def act(self, action: int) -> None:
        if not self.controllable or self.pending or action != 1 or self.since < MIN_GREEN_S:
            return
        cur, nxt = self.greens[self.green], self.greens[(self.green + 1) % len(self.greens)]
        k, between = (cur + 1) % len(self.phases), []
        while k != nxt:                 # the yellow / all-red phases between the two greens
            between.append([k, self.phases[k][1]])
            k = (k + 1) % len(self.phases)
        self.green = (self.green + 1) % len(self.greens)
        if not between:                 # straight to the next green
            self.since = 0.0
            self._show(nxt)
            return
        self.pending = between + [[nxt, 0]]
        self._show(self.pending[0][0])

    def tick(self) -> None:
        """Called after every simulated second."""
        if not self.controllable:
            return
        if not self.pending:
            self.since += 1
            return
        self.pending[0][1] -= 1
        if self.pending[0][1] <= 0:
            self.pending.pop(0)
            if len(self.pending) == 1:  # only the new green is left
                self.pending.clear()
                self.since = 0.0
                self._show(self.greens[self.green])
            elif self.pending:
                self._show(self.pending[0][0])

    def _show(self, phase: int) -> None:
        traci.trafficlight.setPhase(self.tls, phase)
        traci.trafficlight.setPhaseDuration(self.tls, HOLD)

    def waiting(self) -> float:
        return sum(traci.lane.getWaitingTime(l) for l in self.lanes)

    def halting(self) -> int:
        return sum(traci.lane.getLastStepHaltingNumber(l) for l in self.lanes)

    def observe(self) -> np.ndarray:
        obs = np.zeros(OBS_SIZE, dtype=np.float32)
        if self.green < MAX_GREENS:
            obs[self.green] = 1.0
        obs[MAX_GREENS] = 1.0 if self.pending else 0.0
        obs[MAX_GREENS + 1] = min(1.0, self.since / 60.0)
        for i, (lane, cap) in enumerate(zip(self.lanes[:MAX_LANES], self.capacity)):
            obs[MAX_GREENS + 2 + i] = min(1.0, traci.lane.getLastStepHaltingNumber(lane) / cap)
            obs[MAX_GREENS + 2 + MAX_LANES + i] = min(1.0, traci.lane.getLastStepVehicleNumber(lane) / cap)
        return obs

    def reward(self) -> float:
        now = self.waiting()
        r, self.last_wait = (self.last_wait - now) / 100.0, now
        return r


def load_links(cfg: Path) -> dict:
    with open(cfg.parent / "links.json", encoding="utf-8") as f:
        return json.load(f)["junctions"]


def start_sumo(cfg: Path, seed: int, gui: bool = False, extra: list[str] | None = None) -> None:
    exe = os.path.join(SUMO_HOME, "bin", "sumo-gui" if gui else "sumo")
    traci.start([exe, "-c", str(cfg), "--seed", str(seed), "--no-step-log", "true", "--no-warnings", "true",
                 "--time-to-teleport", "120"] + (["--start", "true"] if gui else []) + (extra or []))


class CorridorVecEnv(VecEnv):
    """All corridor lights in one SUMO run, as one vectorised env per light."""

    def __init__(self, cfg: Path = DEFAULT_CFG, episode_s: int = 3600, seed: int = 0, gui: bool = False):
        self.cfg, self.episode_s, self.base_seed, self.gui = Path(cfg), episode_s, seed, gui
        self.episode = 0
        start_sumo(self.cfg, seed, gui)
        self.lights = [Light(jid, l["tls"]) for jid, l in load_links(self.cfg).items()]
        skipped = [l.junction_id for l in self.lights if not l.controllable]
        if skipped:
            print(f"Not controlled (only one green phase): {', '.join(skipped)}")
        self.lights = [l for l in self.lights if l.controllable]
        if not self.lights:
            sys.exit("None of the linked traffic lights can be controlled.")
        obs_space = gym.spaces.Box(0.0, 1.0, (OBS_SIZE,), np.float32)
        super().__init__(len(self.lights), obs_space, gym.spaces.Discrete(2))
        self._actions = np.zeros(self.num_envs, dtype=int)
        self._started = True

    # --- VecEnv interface ---
    def reset(self):
        if not self._started:
            traci.load(["-c", str(self.cfg), "--seed", str(self.base_seed + self.episode), "--no-step-log", "true",
                        "--no-warnings", "true", "--time-to-teleport", "120"])
        self._started = False
        self.episode += 1
        for l in self.lights:
            l.reset()
        return np.stack([l.observe() for l in self.lights])

    def step_async(self, actions):
        self._actions = np.asarray(actions)

    def step_wait(self):
        for l, a in zip(self.lights, self._actions):
            l.act(int(a))
        for _ in range(DECISION_S):
            traci.simulationStep()
            for l in self.lights:
                l.tick()
        obs = np.stack([l.observe() for l in self.lights])
        rewards = np.array([l.reward() for l in self.lights], dtype=np.float32)
        done = traci.simulation.getTime() >= self.episode_s
        dones = np.full(self.num_envs, done)
        infos = [{} for _ in self.lights]
        if done:
            for i in range(self.num_envs):
                infos[i]["terminal_observation"] = obs[i]
                infos[i]["TimeLimit.truncated"] = True
            obs = self.reset()
        return obs, rewards, dones, infos

    def close(self):
        try:
            traci.close()
        except Exception:
            pass

    def get_attr(self, attr_name, indices=None):
        return [getattr(self, attr_name)] * len(self._indices(indices))

    def set_attr(self, attr_name, value, indices=None):
        setattr(self, attr_name, value)

    def env_method(self, method_name, *args, indices=None, **kwargs):
        return [None] * len(self._indices(indices))

    def env_is_wrapped(self, wrapper_class, indices=None):
        return [False] * len(self._indices(indices))

    def _indices(self, indices):
        if indices is None:
            return range(self.num_envs)
        return [indices] if isinstance(indices, int) else indices
