"""Replay a recorded video as if it were live and write what the TV would show.

The live app (runner.py) shows every frame at once and pastes the newest
finished Turkish band on top; the worker reads the newest frame, spends real
time on OCR and translation, then picks the newest frame again. Replay keeps
that timing on a virtual clock: the worker's real processing time is measured
and the band appears in the output video exactly that much later. So a slow
provider shows up in the video as English that stays uncovered for longer.

Used by scripts/compare_providers.py to compare providers on the same clip.
"""

from __future__ import annotations

import bisect
import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from altyazi.pipeline import SubtitleState
from altyazi.runner import POLL_S, next_wait


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Event:
    """The worker finished a frame: from `shown_at` the TV shows `state`."""

    frame_index: int
    frame_time: float
    shown_at: float
    work_s: float
    state: SubtitleState | None
    new_translation: bool


def schedule(
    frames: Iterator[np.ndarray],
    fps: float,
    process: Callable[[np.ndarray, float], SubtitleState | None],
    interval_s: float,
    clock: Callable[[], float] = time.perf_counter,
    ocr_runs: Callable[[], int] | None = None,
    poll_s: float = POLL_S,
) -> list[Event]:
    """Run `process` on the frames the live worker would have seen.

    The worker starts at t=0, takes the newest frame, works for the measured
    time, waits like the live worker (runner.next_wait), and repeats. Only
    events that change what is on screen are returned. `ocr_runs` counts OCR
    passes; without it every pass is treated as an OCR pass.
    """
    events: list[Event] = []
    worker_t = 0.0
    shown: SubtitleState | None = None
    for index, frame in enumerate(frames):
        frame_t = index / fps
        next_frame_t = (index + 1) / fps
        # The newest frame at worker_t is the last one that started by then.
        if next_frame_t <= worker_t:
            continue
        runs_before = ocr_runs() if ocr_runs else 0
        started = clock()
        state = process(frame, worker_t)
        work = clock() - started
        ran_ocr = ocr_runs is None or ocr_runs() != runs_before
        done = worker_t + work
        if state is not shown:
            new = state is not None and (shown is None or state.turkish != shown.turkish)
            events.append(Event(index, frame_t, done, work, state, new))
            shown = state
        worker_t = done + next_wait(interval_s, work, ran_ocr, poll_s)
    return events


class Timeline:
    """State on screen at any video time, from scheduled events."""

    def __init__(self, events: list[Event]):
        self.events = sorted(events, key=lambda e: e.shown_at)
        self._times = [e.shown_at for e in self.events]

    def at(self, t: float) -> Event | None:
        i = bisect.bisect_right(self._times, t) - 1
        return self.events[i] if i >= 0 else None


def parse_srt(text: str) -> list[Cue]:
    cues = []
    for block in re.split(r"\r?\n\s*\r?\n", text.strip()):
        lines = block.strip().splitlines()
        arrow = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if arrow is None:
            continue
        start, end = (_seconds(x.strip()) for x in lines[arrow].split("-->"))
        cues.append(Cue(start, end, " ".join(ln.strip() for ln in lines[arrow + 1 :])))
    return cues


def load_cues(path: str | Path) -> list[Cue]:
    return parse_srt(Path(path).read_text(encoding="utf-8-sig"))


def _seconds(stamp: str) -> float:
    hms, _, ms = stamp.replace(".", ",").partition(",")
    h, m, s = (int(x) for x in hms.split(":"))
    return h * 3600 + m * 60 + s + int(ms or 0) / 1000


def cue_at(cues: list[Cue], t: float, slack: float = 0.3) -> Cue | None:
    """Cue on screen at time t (slack covers frames read right at a cue edge).

    When two cues touch, the later one wins: a frame read just after a cue
    change shows the new line, not the old one.
    """
    exact = [c for c in cues if c.start <= t <= c.end]
    matches = exact or [c for c in cues if c.start - slack <= t <= c.end + slack]
    return max(matches, key=lambda c: c.start) if matches else None


def delays(events: list[Event], cues: list[Cue]) -> list[tuple[Event, float]]:
    """Seconds from each cue's start to its Turkish band (first band per cue)."""
    out: list[tuple[Event, float]] = []
    done: set[float] = set()
    for event in events:
        if not event.new_translation:
            continue
        cue = cue_at(cues, event.frame_time)
        if cue is None or cue.start in done:
            continue
        done.add(cue.start)
        out.append((event, max(0.0, event.shown_at - cue.start)))
    return out
