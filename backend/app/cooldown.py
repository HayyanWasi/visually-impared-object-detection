from dataclasses import dataclass

from app.config import (
    AHEAD_COOLDOWN_SEC,
    CLOSE_COOLDOWN_SEC,
    CONFIRM_TICKS,
    GLOBAL_GAP_SEC,
)


def alert_priority(source: str, zone: str) -> int:
    if source == "stairs":
        return 4 if zone == "close" else 3
    return 2 if zone == "close" else 1


@dataclass(slots=True, frozen=True)
class AlertCandidate:
    source: str  # "obstacle" | "stairs"
    label: str
    zone: str    # "ahead" | "close"
    spoken_text: str

    @property
    def priority(self) -> int:
        return alert_priority(self.source, self.zone)

    @property
    def key(self) -> tuple[str, str]:
        return (self.source, self.label)


class AlertCooldown:
    """2-tick flicker filter, priority picker, and anti-spam cooldowns."""

    def __init__(
        self,
        close_cooldown_sec: float = CLOSE_COOLDOWN_SEC,
        ahead_cooldown_sec: float = AHEAD_COOLDOWN_SEC,
        global_gap_sec: float = GLOBAL_GAP_SEC,
        confirm_ticks: int = CONFIRM_TICKS,
    ) -> None:
        self.close_cooldown_sec = close_cooldown_sec
        self.ahead_cooldown_sec = ahead_cooldown_sec
        self.global_gap_sec = global_gap_sec
        self.confirm_ticks = confirm_ticks
        self._streak: dict[tuple[str, str], int] = {}
        self._last_zone: dict[tuple[str, str], str] = {}
        self._last_spoken_ts: dict[tuple[str, str], float] = {}
        self._last_global_ts: float = -1e9

    def reset(self) -> None:
        self._streak.clear()
        self._last_zone.clear()
        self._last_spoken_ts.clear()
        self._last_global_ts = -1e9

    def evaluate(
        self, candidates: list[AlertCandidate], now: float
    ) -> AlertCandidate | None:
        # Keep only the highest-priority candidate per (source, label).
        best_by_key: dict[tuple[str, str], AlertCandidate] = {}
        for cand in candidates:
            existing = best_by_key.get(cand.key)
            if existing is None or cand.priority > existing.priority:
                best_by_key[cand.key] = cand

        # Update consecutive-tick streaks; reset keys that left the path.
        for key in list(self._streak.keys()):
            if key not in best_by_key:
                del self._streak[key]
                self._last_zone.pop(key, None)
        for key in best_by_key:
            self._streak[key] = self._streak.get(key, 0) + 1

        confirmed = [
            cand
            for key, cand in best_by_key.items()
            if self._streak[key] >= self.confirm_ticks
        ]
        confirmed.sort(key=lambda c: c.priority, reverse=True)

        for cand in confirmed:
            prev_zone = self._last_zone.get(cand.key)
            escalated = (
                (prev_zone == "ahead" and cand.zone == "close")
                or (
                    cand.source == "stairs"
                    and cand.key not in self._last_spoken_ts
                )
            )
            if not escalated and (now - self._last_global_ts) < self.global_gap_sec:
                continue

            cd = (
                self.close_cooldown_sec
                if cand.zone == "close"
                else self.ahead_cooldown_sec
            )
            last_ts = self._last_spoken_ts.get(cand.key, -1e9)
            if not escalated and (now - last_ts) < cd:
                continue

            self._last_spoken_ts[cand.key] = now
            self._last_global_ts = now
            self._last_zone[cand.key] = cand.zone
            return cand

        return None
