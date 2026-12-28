from dataclasses import dataclass
from typing import Literal

from app.config import (
    AHEAD_RATIO,
    CLOSE_BOTTOM_MIN_HEIGHT,
    CLOSE_BOTTOM_RATIO,
    CLOSE_RATIO,
    CORRIDOR_MARGIN,
    CORRIDOR_OVERLAP_MIN,
)

Zone = Literal["quiet", "ahead", "close"]
Direction = Literal["left", "center", "right"]


@dataclass(slots=True, frozen=True)
class ZoneAssessment:
    zone: Zone
    direction: Direction
    in_path: bool


def corridor_bounds(
    frame_w: int, margin: float = CORRIDOR_MARGIN
) -> tuple[float, float]:
    left = frame_w * margin
    right = frame_w * (1.0 - margin)
    return left, right


def assess_zone(
    bbox: list[int],
    frame_w: int,
    frame_h: int,
    corridor_margin: float = CORRIDOR_MARGIN,
    corridor_overlap_min: float = CORRIDOR_OVERLAP_MIN,
    ahead_ratio: float = AHEAD_RATIO,
    close_ratio: float = CLOSE_RATIO,
) -> ZoneAssessment:
    """Classify bbox into quiet/ahead/close inside the central walking path."""
    if frame_w <= 0 or frame_h <= 0:
        return ZoneAssessment(zone="quiet", direction="center", in_path=False)

    x1, y1, x2, y2 = bbox
    left, right = corridor_bounds(frame_w, corridor_margin)
    corridor_w = max(right - left, 1.0)

    cx = (x1 + x2) * 0.5
    overlap_w = max(0.0, min(x2, right) - max(x1, left))
    overlap_ratio = overlap_w / corridor_w

    in_path = (left <= cx <= right) or (overlap_ratio >= corridor_overlap_min)
    if not in_path:
        return ZoneAssessment(zone="quiet", direction="center", in_path=False)

    height_ratio = max(0.0, y2 - y1) / frame_h
    bottom_ratio = y2 / frame_h

    if height_ratio >= close_ratio or (
        bottom_ratio >= CLOSE_BOTTOM_RATIO
        and height_ratio >= CLOSE_BOTTOM_MIN_HEIGHT
    ):
        zone: Zone = "close"
    elif height_ratio >= ahead_ratio:
        zone = "ahead"
    else:
        return ZoneAssessment(zone="quiet", direction="center", in_path=True)

    rel = max(0.0, min(1.0, (cx - left) / corridor_w))
    if rel < (1.0 / 3.0):
        direction: Direction = "left"
    elif rel > (2.0 / 3.0):
        direction = "right"
    else:
        direction = "center"

    return ZoneAssessment(zone=zone, direction=direction, in_path=True)


def phrase_for(label: str, zone: Zone, direction: Direction) -> str:
    base = f"{label.capitalize()} {zone}"
    if direction == "left":
        return f"{base}, slightly left"
    if direction == "right":
        return f"{base}, slightly right"
    return base
