"""Numbers computed from parsed requests."""
import re
from collections import Counter


def top_paths(entries, n=3):
    """The n most requested paths as (path, count), ignoring query strings."""
    return Counter(e["path"].split("?")[0] for e in entries).most_common(n)


def largest(entries, n=3):
    """The n largest responses, biggest first."""
    return sorted(entries, key=lambda e: e["size"], reverse=True)[:n]


def error_rate(entries):
    """Fraction of requests that ended in a 5xx status."""
    if not entries:
        return 0.0
    return sum(e["status"] >= 500 for e in entries) / len(entries)


def by_status(entries, status):
    """Requests with an exact status (404) or a class (5xx)."""
    if not re.fullmatch(r"\d{3}|\dxx", status.lower()):
        raise ValueError(f"invalid status: {status!r}")
    return [e for e in entries if re.fullmatch(status.lower().replace("x", "."), str(e["status"]))]
