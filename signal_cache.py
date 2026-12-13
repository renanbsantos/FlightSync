"""Bounded local cache for numeric scene and audio signatures."""
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
import os

import numpy as np


LIMIT = 128 * 1024 * 1024


def directory():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "FlightSync" / "Cache"


def key(path, kind):
    stat = path.stat()
    identity = (1, kind, str(path.resolve()), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    return directory() / (sha256(repr(identity).encode()).hexdigest() + ".npy")


def trim(folder):
    files = sorted(folder.glob("*.npy"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    total = 0
    for path in files:
        total += path.stat().st_size
        if total > LIMIT:
            path.unlink(missing_ok=True)


def cached(path, kind, compute):
    try:
        target = key(path, kind)
    except OSError:
        return compute()
    try:
        result = np.load(target, allow_pickle=False)
        shape_ok = result.ndim == 1 if kind == "audio" else result.shape[1:] == ((49,) if isinstance(kind,tuple) else (48,))
        if shape_ok and result.dtype == np.float64 and result.size and np.isfinite(result).all():
            return result
    except (OSError, EOFError, ValueError, AttributeError):
        pass
    result = compute()
    if result.nbytes >= LIMIT:
        return result
    try:
        if key(path, kind) != target:
            return result
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            pending = Path(tmp.name)
        try:
            with pending.open("wb") as f:
                np.save(f, result, allow_pickle=False)
            pending.replace(target)
            trim(target.parent)
        finally:
            pending.unlink(missing_ok=True)
    except OSError:
        pass  # A read-only profile or full disk must not prevent analysis.
    return result
