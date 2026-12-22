import os
import resource
import sys
import threading
from pathlib import Path

from fastapi import APIRouter

router = APIRouter(tags=["Health"])


def _cgroup_cpu() -> str | None:
    """CPU allowance of this container (cgroup v2 then v1), e.g. '100000 100000'."""
    for path in (
        Path("/sys/fs/cgroup/cpu.max"),
        Path("/sys/fs/cgroup/cpu/cpu.cfs_quota_us"),
    ):
        try:
            raw = path.read_text(encoding="ascii").strip()
        except OSError:
            continue
        if path.name == "cpu.cfs_quota_us":
            try:
                period = Path("/sys/fs/cgroup/cpu/cpu.cfs_period_us").read_text(
                    encoding="ascii"
                ).strip()
            except OSError:
                period = "?"
            return f"{raw} {period}"
        return raw
    return None


def _peak_rss_mb() -> float:
    """Peak resident set size of this process in MB (portable)."""
    # ru_maxrss is bytes on macOS/BSD, kilobytes on Linux.
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    divisor = 1024 * 1024 if sys.platform == "darwin" else 1024
    return round(peak / divisor, 1)


def _current_rss_mb() -> float | None:
    """Current RSS in MB (Linux /proc; None where unavailable)."""
    try:
        with open("/proc/self/status", encoding="ascii") as status:
            for line in status:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except (OSError, ValueError, IndexError):
        return None
    return None


@router.get("/health")
def health_check():
    # status/message are the original contract; the rest is additive and helps
    # watch memory headroom (Render free = 512 MB) and locate a stuck cutout.
    from app.services import image_service

    # The file version survives an OOM restart of this process, so it shows
    # the stage the previous process died at.
    last_attempt: dict | None = None
    try:
        import json as _json

        last_attempt = _json.loads(image_service._PROGRESS_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        pass

    return {
        "status": "ok",
        "message": "DesiMeme AI backend is running",
        "rss_mb": _current_rss_mb(),
        "peak_rss_mb": _peak_rss_mb(),
        "model_loaded": image_service._session is not None,
        "threads": threading.active_count(),
        "cpu_count": os.cpu_count(),
        "cgroup_cpu": _cgroup_cpu(),
        "last_cutout": dict(image_service._PROGRESS),
        "last_attempt_before_restart": last_attempt,
    }
