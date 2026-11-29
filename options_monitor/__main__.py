"""Run the synthetic research replay with python -m options_monitor."""

import json
from dataclasses import asdict
from decimal import Decimal

from .fixture import events
from .replay import replay


def serialize(value: object) -> str:
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"cannot serialize {type(value).__name__}")


if __name__ == "__main__":
    alerts, _ = replay(events())
    print(json.dumps([asdict(alert) for alert in alerts], indent=2, default=serialize))
