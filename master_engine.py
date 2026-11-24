"""Pure-stdlib handover automation engine for Termux."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol

DEFAULT_HANDOVER_PATH: Path = Path.home() / "HANDOVER.json"
DEFAULT_POLL_INTERVAL: float = 60.0
DEFAULT_MOUNTS: tuple[str, ...] = (
    "/data/data/com.termux/files/home",
    "/storage/emulated/0",
)

logger = logging.getLogger("master_engine")


def parse_poll_interval(
    raw: str | None,
    default: float = DEFAULT_POLL_INTERVAL,
) -> float:
    """Parse POLL_INTERVAL safely without crashing on non-numeric or non-positive input."""
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError:
        logger.warning("Invalid POLL_INTERVAL=%r; using default %.1fs", raw, default)
        return default
    if value <= 0.0 or value != value or value in (float("inf"), float("-inf")):
        logger.warning("Non-positive or non-finite POLL_INTERVAL=%r; using default %.1fs", raw, default)
        return default
    return value


def atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Atomically write JSON with 0600 permissions via tempfile and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass(frozen=True)
class AppConfig:
    handover_path: Path = DEFAULT_HANDOVER_PATH
    poll_interval: float = DEFAULT_POLL_INTERVAL
    mounts: tuple[str, ...] = DEFAULT_MOUNTS
    byte_crit_pct: float = 95.0
    inode_crit_pct: float = 90.0

    @classmethod
    def from_env(cls) -> "AppConfig":
        raw_path = os.getenv("HANDOVER_PATH")
        handover_path = Path(raw_path).expanduser() if raw_path else DEFAULT_HANDOVER_PATH
        poll_interval = parse_poll_interval(os.getenv("POLL_INTERVAL"), DEFAULT_POLL_INTERVAL)
        raw_mounts = os.getenv("AUDIT_MOUNTS")
        if raw_mounts:
            mounts = tuple(m.strip() for m in raw_mounts.split(",") if m.strip()) or DEFAULT_MOUNTS
        else:
            mounts = DEFAULT_MOUNTS
        return cls(
            handover_path=handover_path,
            poll_interval=poll_interval,
            mounts=mounts,
        )


class StateValidator:
    """Loads handover state with last-known-good caching and repeated-error deduplication."""

    def __init__(self, handover_path: Path = DEFAULT_HANDOVER_PATH) -> None:
        self.handover_path = handover_path
        self._last_good_state: Optional[Dict[str, Any]] = None
        self._last_error_key: Optional[str] = None

    def _log_parse_issue(self, err_key: str, message: str, *args: Any) -> None:
        if self._last_error_key != err_key:
            logger.error(message, *args)
            self._last_error_key = err_key
        else:
            logger.warning(message, *args)

    def load_state(self) -> Dict[str, Any]:
        if not self.handover_path.is_file():
            self._last_error_key = None
            return {
                "path": str(self.handover_path),
                "exists": False,
                "stale": False,
                "blockers": [],
                "next_actions": [],
            }
        try:
            raw = self.handover_path.read_text(encoding="utf-8")
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("Top-level handover JSON must be an object")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            err_key = f"{type(exc).__name__}:{exc}"
            self._log_parse_issue(
                err_key,
                "Handover state load/parse failed for %s (%s)",
                self.handover_path,
                err_key,
            )
            if self._last_good_state is not None:
                fallback = dict(self._last_good_state)
                fallback["stale"] = True
                return fallback
            return {
                "path": str(self.handover_path),
                "exists": True,
                "stale": True,
                "blockers": [],
                "next_actions": [],
            }

        self._last_error_key = None
        state = dict(parsed)
        state["path"] = str(self.handover_path)
        state["exists"] = True
        state["stale"] = False
        self._last_good_state = dict(state)
        return state


class StateProcessorProtocol(Protocol):
    """Processor hook called sequentially with (state, config).

    Processors may mutate `state` in place during sequential `run_once` execution;
    do not assume parallel execution or immutable `state` without updating this contract.
    """

    async def process(self, state: Dict[str, Any], config: AppConfig) -> None:
        ...


class StorageTruthChecker:
    """Audits byte and inode usage across mounts using offloaded os.statvfs calls."""

    def __init__(self, mounts: tuple[str, ...] | None = None) -> None:
        self.mounts = mounts

    async def process(self, state: Dict[str, Any], config: AppConfig) -> None:
        targets = self.mounts if self.mounts is not None else config.mounts
        reports: List[Dict[str, Any]] = []
        for mount in targets:
            try:
                st = await asyncio.to_thread(os.statvfs, mount)
            except OSError as exc:
                logger.warning("statvfs failed for %s: %s", mount, exc)
                reports.append({"mount": mount, "error": str(exc)})
                continue

            frsize = st.f_frsize or st.f_bsize
            total_bytes = st.f_blocks * frsize
            avail_bytes = st.f_bavail * frsize
            used_bytes = max(0, total_bytes - avail_bytes)
            byte_used_pct = (
                max(0.0, min(100.0, ((total_bytes - avail_bytes) / total_bytes) * 100.0))
                if total_bytes > 0
                else 0.0
            )

            total_inodes = st.f_files
            avail_inodes = st.f_favail
            used_inodes = max(0, total_inodes - avail_inodes)
            inode_used_pct = (
                max(0.0, min(100.0, ((total_inodes - avail_inodes) / total_inodes) * 100.0))
                if total_inodes > 0
                else 0.0
            )

            entry = {
                "mount": mount,
                "used_bytes": used_bytes,
                "total_bytes": total_bytes,
                "byte_used_pct": round(byte_used_pct, 2),
                "used_inodes": used_inodes,
                "total_inodes": total_inodes,
                "inode_used_pct": round(inode_used_pct, 2),
            }
            reports.append(entry)
            logger.info(
                "Storage %s: bytes=%.1f%% (%d/%d), inodes=%.1f%% (%d/%d)",
                mount,
                byte_used_pct,
                used_bytes,
                total_bytes,
                inode_used_pct,
                used_inodes,
                total_inodes,
            )
            if byte_used_pct > config.byte_crit_pct:
                logger.critical(
                    "Mount %s bytes usage %.1f%% exceeds %.1f%%",
                    mount,
                    byte_used_pct,
                    config.byte_crit_pct,
                )
            if inode_used_pct > config.inode_crit_pct:
                logger.critical(
                    "Mount %s inode exhaustion %.1f%% (%d free, threshold %.1f%%)",
                    mount,
                    inode_used_pct,
                    avail_inodes,
                    config.inode_crit_pct,
                )

        state["storage_audit"] = reports


class BlockerInspector:
    """Logs active blockers and stale-state status from loaded handover state."""

    async def process(self, state: Dict[str, Any], config: AppConfig) -> None:
        if state.get("stale"):
            logger.warning("Operating on cached stale handover state from %s", config.handover_path)
        blockers = state.get("blockers") or []
        active = []
        for b in blockers:
            if not isinstance(b, dict):
                logger.debug("Skipping non-dict blocker entry: %r", b)
                continue
            if b.get("blocking", True):
                active.append(b)
        logger.info("Handover blockers: total=%d, active=%d", len(blockers), len(active))


class NextActionReporter:
    """Summarizes queued next actions and surfaces the top frontier item."""

    def __init__(self, handover_path: Path = DEFAULT_HANDOVER_PATH) -> None:
        self.handover_path = handover_path

    async def process(self, state: Dict[str, Any], config: AppConfig) -> None:
        raw_actions = state.get("next_actions")
        if raw_actions is None:
            raw_actions = state.get("runbook")
        if isinstance(raw_actions, list):
            count = len(raw_actions)
            frontier = raw_actions[0] if raw_actions else None
        else:
            count = 0
            frontier = None
        logger.info(
            "Handover next_actions count=%d frontier=%r (target=%s)",
            count,
            frontier,
            self.handover_path,
        )


class AutomationEngine:
    """Polls handover state off-thread and runs injected StateProcessorProtocol handlers."""

    def __init__(
        self,
        config: AppConfig,
        processors: Optional[List[StateProcessorProtocol]] = None,
        validator: Optional[StateValidator] = None,
    ) -> None:
        self.config = config
        self.validator = validator if validator is not None else StateValidator(config.handover_path)
        self.processors: List[StateProcessorProtocol] = (
            list(processors)
            if processors is not None
            else [
                StorageTruthChecker(config.mounts),
                BlockerInspector(),
                NextActionReporter(config.handover_path),
            ]
        )
        self._stop_event = asyncio.Event()

    def stop(self) -> None:
        self._stop_event.set()

    async def run_once(self) -> Dict[str, Any]:
        state = await asyncio.to_thread(self.validator.load_state)
        for processor in self.processors:
            await processor.process(state, self.config)
        return state

    async def run_forever(self) -> None:
        while not self._stop_event.is_set():
            await self.run_once()
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.config.poll_interval,
                )
            except asyncio.TimeoutError:
                continue


def _install_signal_handlers(loop: asyncio.AbstractEventLoop, engine: AutomationEngine) -> None:
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, engine.stop)
        except NotImplementedError:
            signal.signal(sig, lambda _signum, _frame: engine.stop())


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    config = AppConfig.from_env()
    engine = AutomationEngine(config)
    loop = asyncio.get_running_loop()
    _install_signal_handlers(loop, engine)
    await engine.run_forever()


if __name__ == "__main__":
    asyncio.run(main())
