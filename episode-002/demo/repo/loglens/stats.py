"""Numbers computed from parsed requests."""
from collections import Counter


def top_paths(entries, n=3):
    """The n most requested paths as (path, count), ignoring query strings."""
    for e in entries:
        e["path"] = e["path"].split("?")[0]
    return Counter(e["path"] for e in entries).most_common(n)


def largest(entries, n=3):
    """The n largest responses, biggest first."""
    entries.sort(key=lambda e: e["size"], reverse=True)
    return entries[:n]


def error_rate(entries):
    """Fraction of requests that ended in a 5xx status."""
    if not entries:
        return 0.0
    return sum(e["status"] >= 500 for e in entries) / len(entries)
