"""Read access logs in the combined format."""
import re
from datetime import datetime

LINE = re.compile(
    r'(?P<ip>\S+) \S+ \S+ \[(?P<time>[^\]]+)\] '
    r'"(?P<method>[A-Z]+) (?P<path>\S+) [^"]*" '
    r'(?P<status>\d{3}) (?P<size>\d+|-)(?!\S)'
)


def parse_line(line):
    """Return one request as a dict, or None if the line is not a request."""
    m = LINE.match(line)
    if not m:
        return None
    return {
        "ip": m["ip"],
        "time": datetime.strptime(m["time"], "%d/%b/%Y:%H:%M:%S %z"),
        "method": m["method"],
        "path": m["path"],
        "status": int(m["status"]),
        "size": 0 if m["size"] == "-" else int(m["size"]),
    }


def parse(lines):
    """Parse many lines, skipping the ones that are not requests."""
    return [e for e in map(parse_line, lines) if e]
