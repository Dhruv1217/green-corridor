"""Green-corridor logic: which junctions are on the route, and when each turns green.

Pure Python with no web or SUMO code, so it is easy to unit-test (see tests/).

Life of a junction on a trip:
    normal --(ambulance ETA <= PRECLEAR_SECONDS)--> clearing (forced green)
    clearing --(ambulance passed for N readings, or MAX_HOLD reached)--> released
'released' hands the junction back to the RL controller.
"""
from dataclasses import dataclass, field

from . import config
from .geo import LatLng, cumulative_m, densify, nearest_index


@dataclass
class CorridorJunction:
    id: str
    pos_m: float               # distance along the route where the junction sits
    state: str = "normal"
    green_since: float | None = None
    pass_count: int = 0


@dataclass
class Corridor:
    route: list[LatLng]
    junctions: list[CorridorJunction] = field(default_factory=list)
    cum: list[float] = field(default_factory=list)
    last_index: int = 0
    position_m: float = 0.0
    speed_mps: float = config.DEFAULT_SPEED_MPS

    @classmethod
    def build(cls, route: list[LatLng], all_junctions: list[dict]) -> "Corridor":
        dense = densify(route)
        cum = cumulative_m(dense)
        matched = []
        for j in all_junctions:
            i, d = nearest_index(dense, (j["lat"], j["lng"]))
            if d <= config.JUNCTION_MATCH_RADIUS_M:
                matched.append(CorridorJunction(id=j["id"], pos_m=cum[i]))
        matched.sort(key=lambda c: c.pos_m)
        return cls(route=dense, junctions=matched, cum=cum)

    @property
    def junction_ids(self) -> list[str]:
        return [j.id for j in self.junctions]

    @property
    def remaining_m(self) -> float:
        return max(0.0, self.cum[-1] - self.position_m)

    @property
    def eta_s(self) -> float:
        return self.remaining_m / self.speed_mps

    def _snap(self, p: LatLng) -> float:
        """Distance along the route, searching near the last position so GPS noise can't jump backwards far."""
        start = max(0, self.last_index - 20)
        i, _ = nearest_index(self.route[start:], p)
        self.last_index = start + i
        return self.cum[self.last_index]

    def update(self, p: LatLng, speed_mps: float | None, now: float) -> list[tuple[str, str]]:
        """Feed one GPS reading. Returns the signal changes [(junction_id, new_state), ...]."""
        self.position_m = self._snap(p)
        if speed_mps and speed_mps > 0.5:
            self.speed_mps = speed_mps
        changes: list[tuple[str, str]] = []
        for j in self.junctions:
            if j.state == "released":
                continue
            ahead_m = j.pos_m - self.position_m
            if j.state == "normal":
                if ahead_m < -config.PASS_MARGIN_M:
                    j.state = "released"          # skipped (e.g. GPS jump): never force it
                    changes.append((j.id, j.state))
                    continue
                if ahead_m / self.speed_mps <= config.PRECLEAR_SECONDS:
                    j.state, j.green_since = "clearing", now
                    changes.append((j.id, j.state))
            elif j.state == "clearing":
                j.pass_count = j.pass_count + 1 if ahead_m < -config.PASS_MARGIN_M else 0
                held_too_long = now - (j.green_since or now) > config.MAX_HOLD_SECONDS
                if j.pass_count >= config.PASS_CONFIRM_READINGS or held_too_long:
                    j.state = "released"
                    changes.append((j.id, j.state))
        return changes

    def release_all(self) -> list[tuple[str, str]]:
        """Trip cancelled or finished: hand every forced junction back."""
        changes = []
        for j in self.junctions:
            if j.state == "clearing":
                j.state = "released"
                changes.append((j.id, j.state))
        return changes

    @property
    def arrived(self) -> bool:
        return self.remaining_m < 25
