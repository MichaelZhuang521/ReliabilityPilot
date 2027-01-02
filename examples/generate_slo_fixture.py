"""Write a deterministic seven-hour synthetic trace series to stdout."""
import json

START = 1700000000
for minute in range(421):
    print(json.dumps(dict(trace=f"synthetic-{minute:03}", timestamp=START+60*minute,
                          total_ms=150 if 330 < minute <= 390 else 10)))
