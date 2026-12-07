import numpy as np
import pytest

from altyazi.overlay import RenderedBand
from altyazi.pipeline import SubtitleState
from altyazi.replay import Cue, Timeline, cue_at, delays, parse_srt, schedule


def _state(tr: str) -> SubtitleState:
    band = RenderedBand(0, 0, np.zeros((1, 1, 3), np.uint8), tr)
    return SubtitleState(tr.upper(), tr, "fake", (0, 0, 1, 1), band)


class FakeWorker:
    """Returns a scripted state per frame and advances a fake clock by `cost`."""

    def __init__(self, states, cost):
        self.states = states
        self.cost = cost
        self.now = 0.0
        self.seen: list[int] = []

    def clock(self) -> float:
        return self.now

    def process(self, frame, now):
        index = int(frame[0, 0])
        self.seen.append(index)
        self.now += self.cost(index)
        return self.states(index)


def _frames(n):
    return (np.full((1, 1), i, np.int32) for i in range(n))


def test_schedule_skips_frames_while_worker_is_busy():
    a = _state("a")
    worker = FakeWorker(lambda i: a if i >= 10 else None, cost=lambda i: 0.5 if i >= 10 else 0.01)
    events = schedule(_frames(40), 10.0, worker.process, 0.1, worker.clock)

    # Frames 0..9 every 0.1 s, then frame 10 takes 0.5 s, so the next one is frame 15.
    assert worker.seen[:12] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15]
    (event,) = events
    assert event.frame_index == 10 and event.state is a and event.new_translation
    assert event.shown_at == pytest.approx(1.5)
    assert event.work_s == pytest.approx(0.5)


def test_schedule_records_only_screen_changes():
    a, b = _state("a"), _state("b")
    script = {0: None, 1: a, 2: a, 3: None, 4: b, 5: b}
    worker = FakeWorker(lambda i: script[i], cost=lambda i: 0.0)
    events = schedule(_frames(6), 1.0, worker.process, 1.0, worker.clock)
    assert [(e.frame_index, e.state and e.state.turkish) for e in events] == [
        (1, "a"),
        (3, None),
        (4, "b"),
    ]
    assert [e.new_translation for e in events] == [True, False, True]


def test_timeline_returns_state_shown_at_time():
    a, b = _state("a"), _state("b")
    worker = FakeWorker(lambda i: a if i < 3 else b, cost=lambda i: 0.25)
    timeline = Timeline(schedule(_frames(6), 1.0, worker.process, 1.0, worker.clock))
    assert timeline.at(0.2) is None  # first result not ready yet
    assert timeline.at(0.25).state is a
    assert timeline.at(3.2).state is a
    assert timeline.at(3.25).state is b


SRT = """1
00:00:01,000 --> 00:00:02,500
You're a jerk,
Thom.

2
00:01:02,000 --> 00:01:04,250
Go!
"""


def test_parse_srt_joins_lines():
    assert parse_srt(SRT) == [Cue(1.0, 2.5, "You're a jerk, Thom."), Cue(62.0, 64.25, "Go!")]
    assert parse_srt("garbage") == []


def test_delays_measure_from_cue_start_once_per_cue():
    cues = parse_srt(SRT)
    a, a2, b = _state("a"), _state("a2"), _state("b")
    worker_events = [
        # (frame_time, shown_at, state)
        (1.1, 2.0, a),
        (1.5, 2.2, a2),  # OCR re-read the same cue: not a second delay
        (62.0, 62.4, b),
        (30.0, 30.5, _state("stray")),  # no cue on screen
    ]
    from altyazi.replay import Event

    events = [Event(0, ft, sa, 0.0, st, True) for ft, sa, st in worker_events]
    result = [(e.state.turkish, round(d, 2)) for e, d in delays(events, cues)]
    assert result == [("a", 1.0), ("b", 0.4)]
    assert cue_at(cues, 2.7) is cues[0]  # slack after the end
    assert cue_at(cues, 10) is None


def test_cue_at_prefers_the_new_cue_at_a_change():
    first, second = Cue(5.0, 7.0, "Look Celia."), Cue(7.0, 10.5, "You have your robotics.")
    assert cue_at([first, second], 7.1) is second
    assert cue_at([first, second], 6.9) is first


def test_delay_of_back_to_back_cue_counts_from_its_own_start():
    from altyazi.replay import Event

    cues = [Cue(7.0, 10.5, "You have your robotics."), Cue(10.8, 14.0, "Why don't you admit it?")]
    events = [
        Event(0, 7.2, 7.6, 0.4, _state("a"), True),
        Event(0, 10.8, 11.3, 0.5, _state("b"), True),
    ]
    assert [round(d, 2) for _, d in delays(events, cues)] == [0.6, 0.5]


def test_schedule_polls_quickly_while_nothing_changes():
    a = _state("a")
    runs = {"n": 0}

    def process(frame, now):
        index = int(frame[0, 0])
        if index >= 30:  # the subtitle appears at frame 30 (0.5 s at 60 fps)
            runs["n"] += 1
            worker.now += 0.09
            return a
        worker.now += 0.002  # cheap change check, no OCR
        return None

    worker = FakeWorker(None, None)
    events = schedule(
        _frames(60), 60.0, process, 0.12, worker.clock, ocr_runs=lambda: runs["n"], poll_s=0.03
    )
    (event,) = events
    # Polling every ~32 ms finds the line within one poll of 0.5 s, not up to 120 ms later.
    assert 0.5 <= event.frame_time < 0.54
    assert event.shown_at == pytest.approx(event.frame_time + 0.09, abs=0.02)
