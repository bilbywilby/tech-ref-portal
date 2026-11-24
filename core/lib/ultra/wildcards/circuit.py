"""Circuit breaker: CLOSED -> (threshold failures) -> OPEN -> (cooldown)
-> HALF_OPEN -> (probe success) -> CLOSED | (probe failure) -> OPEN.
Injectable clock makes state-machine tests deterministic.
"""
import time

CLOSED, OPEN, HALF_OPEN = "closed", "open", "half_open"


class CircuitOpen(RuntimeError):
    """Call refused because the breaker is open."""


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 5, cooldown: float = 30.0,
                 max_half_open_probes: int = 1, clock=time.time):
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        self.failure_threshold = failure_threshold
        self.cooldown = cooldown
        self.max_probes = max_half_open_probes
        self.clock = clock
        self.state = CLOSED
        self.failures = 0
        self.opened_at = 0.0
        self.probes = 0

    def call(self, fn, *args, **kwargs):
        now = self.clock()
        if self.state == OPEN:
            if now - self.opened_at < self.cooldown:
                raise CircuitOpen(f"circuit open; retry after "
                                  f"{self.opened_at + self.cooldown - now:.1f}s")
            self.state, self.probes = HALF_OPEN, 0   # cooldown elapsed
        if self.state == HALF_OPEN:
            if self.probes >= self.max_probes:
                raise CircuitOpen("half-open probe budget exhausted")
        try:
            result = fn(*args, **kwargs)
        except Exception:
            self._on_failure(now)
            raise
        self._on_success()
        return result

    def _on_success(self):
        self.failures, self.probes = 0, 0
        self.state = CLOSED

    def _on_failure(self, now: float):
        self.failures += 1
        if self.state == HALF_OPEN or self.failures >= self.failure_threshold:
            self.state, self.opened_at = OPEN, now

    def reset(self):
        self.state, self.failures, self.probes = CLOSED, 0, 0
