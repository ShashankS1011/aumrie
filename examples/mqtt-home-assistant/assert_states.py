"""Assert the Home Assistant states produced by run.sh.

Usage: assert_states.py available|unavailable STATES_JSON

The available check proves that discovery created the aumrie entities and
that the third canned door interaction reached Home Assistant. The
unavailable check proves that stopping the publisher trips its last will
instead of leaving stale entity values behind.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Literal, cast

DOOR_ENTITY = "event.aumrie_kitchen_door_interaction"
Expected = Literal["available", "unavailable"]


def check_states(states: list[dict[str, object]], expected: Expected) -> list[str]:
    aumrie = [state for state in states if ".aumrie_" in str(state.get("entity_id", ""))]
    if not aumrie:
        return ["no aumrie entities were discovered"]

    if expected == "unavailable":
        still_available = [
            str(state["entity_id"]) for state in aumrie if state.get("state") != "unavailable"
        ]
        if still_available:
            return [f"entities are still available: {', '.join(still_available)}"]
        return []

    errors: list[str] = []
    unavailable = [
        str(state["entity_id"]) for state in aumrie if state.get("state") == "unavailable"
    ]
    if unavailable:
        errors.append(f"entities are unavailable: {', '.join(unavailable)}")

    door = next((state for state in aumrie if state.get("entity_id") == DOOR_ENTITY), None)
    if door is None:
        errors.append(f"{DOOR_ENTITY} was not discovered")
        return errors
    if door.get("state") in {"unknown", "unavailable"}:
        errors.append(f"{DOOR_ENTITY} has no recorded interaction")
    attributes = door.get("attributes")
    event_type = attributes.get("event_type") if isinstance(attributes, dict) else None
    if event_type != "take":
        errors.append(f"{DOOR_ENTITY} event_type is {event_type!r}, expected 'take'")
    return errors


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in {"available", "unavailable"}:
        print("usage: assert_states.py available|unavailable STATES_JSON", file=sys.stderr)
        return 2
    states = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    if not isinstance(states, list):
        print("error: states JSON is not a list", file=sys.stderr)
        return 1
    errors = check_states(states, cast(Expected, argv[1]))
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Home Assistant aumrie entities are {argv[1]} as expected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
