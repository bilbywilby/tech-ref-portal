"""Circuit breaker: CLOSED -> (threshold failures) -> OPEN -> (cooldown)
-> HALF_OPEN -> (probe success) -> CLOSED | (probe failure) -> OPEN.
Injectable clock makes state-machine tests deterministic.
"""
import time

CLOSED, OPEN, HALF_OPEN = "closed", "open", "half_open"


class CircuitOpen(RuntimeError):
    """Call refused because the breaker is open."""


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 5,
        cooldown: float = 30.0,
        max_half_open_probes: int = 1,
        clock=time.time,
    ):
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        self.failure_threshold = failure_threshold
        self.cooldown = cooldown
        self.max_probes = max_half_open_probes
        self.clock = clock
        self._state = CLOSED
        self.failures = 0
        self.opened_at = 0.0
        self.probes = 0

    @property
    def state(self) -> str:
        if self._state == OPEN and (self.clock() - self.opened_at) >= self.cooldown:
            return HALF_OPEN
        return self._state

    @state.setter
    def state(self, value: str) -> None:
        self._state = value

    def call(self, fn, *args, **kwargs):
        now = self.clock()
        current = self.state
        if current == OPEN:
            raise CircuitOpen(
                f"circuit open; retry after {self.opened_at + self.cooldown - now:.1f}s"
            )
        if current == HALF_OPEN:
            if self._state == OPEN:
                self._state = HALF_OPEN
                self.probes = 0
            if self.probes >= self.max_probes:
                raise CircuitOpen("half-open probe budget exhausted")
            self.probes += 1
        try:
            result = fn(*args, **kwargs)
        except Exception:
            self._on_failure(now)
            raise
        self._on_success()
        return result

    def _on_success(self):
        self.failures, self.probes = 0, 0
        self._state = CLOSED

    def _on_failure(self, now: float):
        self.failures += 1
        if self._state == HALF_OPEN or self.failures >= self.failure_threshold:
            self._state, self.opened_at = OPEN, now
            self.probes = 0

    def reset(self):
        self._state, self.failures, self.probes = CLOSED, 0, 0
