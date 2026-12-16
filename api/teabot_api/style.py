"""Controlled non-determinism for TeaBot, for practising how to test non-deterministic agents.

Off (the default) = every reply is exactly the same as before. On = TeaBot varies like an AI agent would:
  - wording: picks one of several phrasings
  - order: lists products in a shuffled order
  - choice: `recommend` picks one of several valid teas
  - extras: sometimes adds a tip
  - faults: with probability TEABOT_FAULT_RATE (default 0.05) a reply contains a planted wrong fact
  - latency: waits a random 0-TEABOT_MAX_DELAY_MS ms (default 1500)

Every varied reply reports the seed it used. Sending the same seed with the same message (and the same
TeaBag state) reproduces the same reply, which is how you replay a failure.
Prices, totals and orders stay exact; only the reply text varies.
"""

import os
import random
import time
from typing import List, Optional, Sequence, TypeVar

T = TypeVar("T")


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def variation_default() -> bool:
    return os.environ.get("TEABOT_VARIATION", "0").strip().lower() in ("1", "true", "on", "yes")


class Style:
    def __init__(self, on: bool = False, seed: Optional[int] = None):
        self.on = on
        self.seed = (seed if seed is not None else random.SystemRandom().randrange(1, 10**9)) if on else None
        self.rng = random.Random(self.seed)
        self.fault_rate = min(max(_env_float("TEABOT_FAULT_RATE", 0.05), 0.0), 1.0)
        self.max_delay_ms = max(_env_float("TEABOT_MAX_DELAY_MS", 1500), 0.0)
        self.fault: Optional[str] = None  # set to a description when a planted fault is used

    @classmethod
    def for_request(cls, variation: Optional[bool] = None, seed: Optional[int] = None) -> "Style":
        return cls(on=variation_default() if variation is None else variation, seed=seed)

    # Off: always the first option, so the old exact wording is kept.
    def pick(self, options: Sequence[T]) -> T:
        return self.rng.choice(options) if self.on else options[0]

    def shuffled(self, items: List[T]) -> List[T]:
        items = list(items)
        if self.on:
            self.rng.shuffle(items)
        return items

    def maybe(self, probability: float) -> bool:
        return self.on and self.rng.random() < probability

    def inject_fault(self, description: str) -> bool:
        """Roll for a planted wrong fact; records it so tests can compare against the truth."""
        if self.fault is None and self.maybe(self.fault_rate):
            self.fault = description
            return True
        return False

    def delay(self) -> None:
        if self.on and self.max_delay_ms:
            time.sleep(self.rng.uniform(0, self.max_delay_ms) / 1000)

    def report(self) -> dict:
        return {"on": self.on, "seed": self.seed, "fault": self.fault}


OFF = Style(on=False)
