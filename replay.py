"""Replay synthetic one-second probe intervals. No network access."""
import argparse
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path

TRACE = Path(__file__).with_name("telemetry.csv")
# Maximum round trip (ms), jitter (ms), loss (%). These are exercise policies.
LIMITS = {"voice": (150, 20, 1), "invoice": (180, 40, 5)}
OTHER = {"A": "B", "B": "A"}


@dataclass(frozen=True)
class Probe:
    rtt: float
    jitter: float
    loss: float
    tunnel: bool = True
    route: bool = True

    def __post_init__(self):
        if any(not math.isfinite(x) or x < 0 for x in (self.rtt, self.jitter, self.loss)) or self.loss > 100:
            raise ValueError("Invalid telemetry")

    def available(self):
        return self.tunnel and self.route and self.loss < 100

    def healthy(self, app):
        delay, variation, drops = LIMITS[app]
        return self.available() and self.rtt <= delay and self.jitter <= variation and self.loss <= drops


class Steering:
    """Each application and destination gets its own counters."""

    def __init__(self, app):
        if app not in LIMITS:
            raise ValueError("Unknown application")
        self.app = app
        self.path = None
        self.bad = self.good_a = 0

    def step(self, a, b):
        pair = {"A": a, "B": b}
        ok = {key: probe.healthy(self.app) for key, probe in pair.items()}
        self.good_a = self.good_a + 1 if ok["A"] else 0
        current = self.path
        if current is None or not pair[current].available():
            self.path = next((k for k in pair if ok[k]), None)
            self.bad = 0
            return self.path, ("NO_PATH" if self.path is None else
                               "HARD_SWITCH" if current else "SELECT")
        self.bad = 0 if ok[current] else self.bad + 1
        if self.bad >= 2 and ok[OTHER[current]]:
            self.path, self.bad = OTHER[current], 0
            return self.path, "BROWNOUT_SWITCH"
        if self.bad:
            return current, "DEGRADED"
        if current == "B" and self.good_a >= 3:
            self.path = "A"
            return self.path, "FAILBACK"
        return current, "STAY"


def flag(value):
    if value not in ("0", "1"):
        raise ValueError("Flags must be 0 or 1")
    return value == "1"


def probe(row, prefix):
    return Probe(*(float(row[prefix + name]) for name in ("rtt", "jitter", "loss")),
                 flag(row[prefix + "tunnel"]), flag(row[prefix + "route"]))


def replay(rows):
    states, last = {}, {}
    for row in rows:
        target = row["site"], row["cloud"]
        t = int(row["second"])
        if t != last.get(target, -1) + 1:
            raise ValueError("Each site/cloud stream must be contiguous from second zero")
        last[target] = t
        a, b = probe(row, "a_"), probe(row, "b_")
        for app in LIMITS:
            key = target + (app,)
            if key not in states:
                states[key] = Steering(app)
            path, event = states[key].step(a, b)
            yield dict(site=target[0], cloud=target[1], second=t, app=app, path=path, event=event)


def load(path=TRACE):
    with path.open(newline="", encoding="utf-8") as f:
        events = list(replay(csv.DictReader(f)))
    if not events:
        raise ValueError("Empty trace")
    return events


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=TRACE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    events = load(args.csv)
    if args.json:
        print(json.dumps(events, indent=2))
    else:
        print("Synthetic replay | seconds from start of each trace | STAY omitted")
        for e in events:
            if e["event"] != "STAY":
                print("{site:3} {cloud:5} t={second:<2} {app:7} {path}  {event}".format(**e))
