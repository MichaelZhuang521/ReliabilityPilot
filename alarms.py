"""Replay synthetic SkyWalking webhook arrays offline."""
import json
import sys


def incidents(events):
    if not isinstance(events, list):
        raise ValueError("Expected a webhook array")
    seen = {}
    for event in events:
        if not isinstance(event, dict) or not all(
            isinstance(event.get(key), str) and event[key].strip()
            for key in ("uuid", "name", "ruleName")
        ):
            raise ValueError("Missing alarm identity")
        start = event.get("startTime")
        end = event.get("recoveryTime", 0)
        if type(start) is not int or start <= 0 or type(end) is not int or (end and end < start):
            raise ValueError("Invalid millisecond timestamps")
        key = (event["uuid"], event["name"], event["ruleName"], start)
        seen[key] = max(end, seen.get(key, 0))
    return [dict(uuid=uid, service=name, rule=rule, start_ms=start,
                 duration_ms=end-start if end else None, state="closed" if end else "open")
            for (uid, name, rule, start), end in sorted(seen.items())]


if __name__ == "__main__":
    print(json.dumps(incidents(json.load(sys.stdin)), indent=2))
