#!/usr/bin/env python3
"""One /metrics scrape (running/waiting) shared by the bench scripts;
one call per check because port-forwarded scrapes wedged."""
import math
import time
import urllib.request


class Sample:
    """running/waiting from one scrape."""

    __slots__ = ("running", "waiting")

    def __init__(self, running=None, waiting=None):
        self.running = running
        self.waiting = waiting

    @property
    def idle(self):
        return self.running == 0 and self.waiting == 0


def sample(port, timeout=8):
    """Scrape once."""
    s = Sample()
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics",
                                timeout=timeout) as r:
        for ln in r.read().decode().splitlines():
            if ln.startswith("#"):
                continue
            try:
                v = float(ln.rsplit(" ", 1)[-1])
            except ValueError:
                continue
            if ln.startswith("vllm:num_requests_running{"):
                s.running = (s.running or 0) + v
            elif ln.startswith("vllm:num_requests_waiting{"):
                s.waiting = (s.waiting or 0) + v
    if s.running is not None and not math.isfinite(s.running):
        s.running = None
    if s.waiting is not None and not math.isfinite(s.waiting):
        s.waiting = None
    return s


def wait_idle(port, tries=60, delay=5):
    """Block until the engine is quiet twice running, then return that Sample.

    Benchmarks must gate on 0 running / 0 waiting -- production traffic contaminates the numbers.

    TWO consecutive idle scrapes: a single one can land in
    the gap between two production requests and read idle on a busy engine.

    On timeout this returns a NON-idle Sample rather than raising; every caller
    must check `.idle` and exclude the rep, because the alternative is silently
    averaging a contaminated run into the result.
    """
    s = sample(port)
    for _ in range(tries):
        if s.idle:
            time.sleep(1)
            confirm = sample(port)
            if confirm.idle:
                return confirm
            s = confirm
            continue
        time.sleep(delay)
        s = sample(port)
    return Sample()
