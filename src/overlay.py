"""Broadcast-style overlays for the annotated tracking video.

Pure drawing helpers so they can be unit-tested without a real match:
  * match clock from period + video seconds
  * a rolling possession meter (nearest player to the ball)
  * a corner mini-map (2D pitch with live player/ball dots)
  * a top HUD bar (clock, possession bar, camera state)

All coordinates for the mini-map are PITCH coordinates (same units as the
tracking CSV's x/y), with x along the length (0..pitch_len) and y across the
width (0..pitch_wid). Colours are BGR to match OpenCV.
"""
from __future__ import annotations
import math
from typing import Iterable

import cv2
import numpy as np

HOME_BGR = (40, 210, 70)     # green
AWAY_BGR = (40, 145, 255)    # orange
BALL_BGR = (40, 40, 240)     # red
INK = (245, 245, 245)
PANEL = (28, 24, 20)


def match_clock_seconds(period: int, video_seconds: float, start_seconds: float) -> float:
    """Elapsed match time in seconds. Period 1 starts at 0, period 2 at 45:00,
    extra periods continue at 90:00, 105:00. Uses each period's own video start."""
    base = {1: 0.0, 2: 45 * 60.0, 3: 90 * 60.0, 4: 105 * 60.0}.get(int(period), 0.0)
    return max(0.0, base + (video_seconds - start_seconds))


def fmt_mmss(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    m, s = divmod(int(round(seconds)), 60)
    return f"{m:02d}:{s:02d}"


def nearest_team(ball_xy, players: Iterable[tuple[str, float, float]], max_dist: float = 1500.0):
    """Team ('home'/'away') of the player closest to the ball, or None.
    players: iterable of (team, x, y) in pitch units. max_dist caps a wild match."""
    if ball_xy is None or not np.all(np.isfinite(ball_xy)):
        return None
    bx, by = float(ball_xy[0]), float(ball_xy[1])
    best, best_d = None, max_dist
    for team, x, y in players:
        if team not in ("home", "away") or not (math.isfinite(x) and math.isfinite(y)):
            continue
        d = math.hypot(x - bx, y - by)
        if d < best_d:
            best, best_d = team, d
    return best


class PossessionMeter:
    """Rolling-window possession from per-frame nearest-team votes."""

    def __init__(self, window_seconds: float = 60.0) -> None:
        self.window = float(window_seconds)
        self._events: list[tuple[float, str]] = []  # (t_seconds, team)

    def update(self, team: str | None, t_seconds: float) -> None:
        if team in ("home", "away"):
            self._events.append((float(t_seconds), team))
            cutoff = t_seconds - self.window
            if self._events[0][0] < cutoff - 5:  # prune lazily
                self._events = [e for e in self._events if e[0] >= cutoff]

    def pct(self, now: float | None = None) -> tuple[int, int]:
        ev = self._events
        if now is not None:
            ev = [e for e in ev if e[0] >= now - self.window]
        h = sum(1 for _, t in ev if t == "home")
        a = sum(1 for _, t in ev if t == "away")
        tot = h + a
        if not tot:
            return 50, 50
        hp = int(round(100 * h / tot))
        return hp, 100 - hp


def _pitch_to_px(x, y, rx, ry, rw, rh, pitch_len, pitch_wid):
    mx = rx + (float(x) / pitch_len) * rw
    my = ry + (float(y) / pitch_wid) * rh
    return int(round(mx)), int(round(my))


def draw_minimap(frame, players, ball_xy, pitch_len, pitch_wid,
                 width_px: int = 320, margin: int = 18) -> None:
    """Draw a 2D pitch with player/ball dots in the bottom-right corner."""
    h, w = frame.shape[:2]
    rw = width_px
    rh = int(round(rw * pitch_wid / pitch_len))
    rx = w - rw - margin
    ry = h - rh - margin

    panel = frame.copy()
    cv2.rectangle(panel, (rx - 8, ry - 8), (rx + rw + 8, ry + rh + 8), (30, 70, 35), -1)
    cv2.addWeighted(panel, 0.72, frame, 0.28, 0, frame)
    cv2.rectangle(frame, (rx, ry), (rx + rw, ry + rh), (235, 235, 235), 2)
    cv2.line(frame, (rx + rw // 2, ry), (rx + rw // 2, ry + rh), (235, 235, 235), 1)
    cv2.circle(frame, (rx + rw // 2, ry + rh // 2), max(6, rh // 8), (235, 235, 235), 1)

    for team, x, y in players:
        if not (math.isfinite(x) and math.isfinite(y)):
            continue
        px, py = _pitch_to_px(x, y, rx, ry, rw, rh, pitch_len, pitch_wid)
        if not (rx <= px <= rx + rw and ry <= py <= ry + rh):
            continue
        color = HOME_BGR if team == "home" else AWAY_BGR if team == "away" else (180, 180, 180)
        cv2.circle(frame, (px, py), 5, color, -1)
        cv2.circle(frame, (px, py), 5, (20, 20, 20), 1)

    if ball_xy is not None and np.all(np.isfinite(ball_xy)):
        px, py = _pitch_to_px(ball_xy[0], ball_xy[1], rx, ry, rw, rh, pitch_len, pitch_wid)
        if rx <= px <= rx + rw and ry <= py <= ry + rh:
            cv2.circle(frame, (px, py), 4, (255, 255, 255), -1)
            cv2.circle(frame, (px, py), 4, BALL_BGR, 1)


def draw_hud(frame, clock_str: str, poss_home: int, poss_away: int,
             camera_state: str = "", home_label: str = "HOME", away_label: str = "AWAY") -> None:
    """Top bar: match clock (centre) and a home/away possession bar."""
    h, w = frame.shape[:2]
    bar_h = 54
    panel = frame.copy()
    cv2.rectangle(panel, (0, 0), (w, bar_h), PANEL, -1)
    cv2.addWeighted(panel, 0.6, frame, 0.4, 0, frame)

    # clock, centred
    clock = clock_str
    (tw, th), _ = cv2.getTextSize(clock, cv2.FONT_HERSHEY_DUPLEX, 1.0, 2)
    cv2.putText(frame, clock, (w // 2 - tw // 2, 38), cv2.FONT_HERSHEY_DUPLEX, 1.0, INK, 2, cv2.LINE_AA)

    # possession bar, left side
    pb_x, pb_y, pb_w, pb_h = 20, 16, 260, 22
    split = int(pb_w * poss_home / 100)
    cv2.rectangle(frame, (pb_x, pb_y), (pb_x + split, pb_y + pb_h), HOME_BGR, -1)
    cv2.rectangle(frame, (pb_x + split, pb_y), (pb_x + pb_w, pb_y + pb_h), AWAY_BGR, -1)
    cv2.rectangle(frame, (pb_x, pb_y), (pb_x + pb_w, pb_y + pb_h), (15, 15, 15), 1)
    cv2.putText(frame, f"{poss_home}%", (pb_x + 6, pb_y + 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (15, 15, 15), 1, cv2.LINE_AA)
    cv2.putText(frame, f"{poss_away}%", (pb_x + pb_w - 40, pb_y + 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (15, 15, 15), 1, cv2.LINE_AA)
    cv2.putText(frame, "POSSESSION", (pb_x, pb_y + pb_h + 15), cv2.FONT_HERSHEY_SIMPLEX, 0.4, INK, 1, cv2.LINE_AA)

    # camera state, right side
    if camera_state:
        label = f"CAM: {camera_state.upper()}"
        (tw2, _), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.putText(frame, label, (w - tw2 - 20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.5, INK, 1, cv2.LINE_AA)
    cv2.putText(frame, "GREEN = home   ORANGE = away", (w - 290, 48),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1, cv2.LINE_AA)
