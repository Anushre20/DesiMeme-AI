import resource
import sys

from fastapi import APIRouter

router = APIRouter(tags=["Health"])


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

    return {
        "status": "ok",
        "message": "DesiMeme AI backend is running",
        "rss_mb": _current_rss_mb(),
        "peak_rss_mb": _peak_rss_mb(),
        "model_loaded": image_service._session is not None,
        "last_cutout": dict(image_service._PROGRESS),
    }
