from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, cast


def load_assert_states() -> ModuleType:
    path = (
        Path(__file__).parents[1]
        / "examples"
        / "mqtt-home-assistant"
        / "assert_states.py"
    )
    spec = importlib.util.spec_from_file_location("assert_states", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


assert_states = cast(Any, load_assert_states())


def make_states(
    door_state: str = "2026-12-23T00:00:00+00:00",
    event_type: str = "take",
    sensor_state: str = "2",
) -> list[dict[str, object]]:
    return [
        {
            "entity_id": assert_states.DOOR_ENTITY,
            "state": door_state,
            "attributes": {"event_type": event_type},
        },
        {
            "entity_id": "sensor.aumrie_kitchen_eggs",
            "state": sensor_state,
            "attributes": {},
        },
        {"entity_id": "sun.sun", "state": "above_horizon", "attributes": {}},
    ]


def test_available_states_pass() -> None:
    assert assert_states.check_states(make_states(), "available") == []


def test_available_states_require_the_last_door_event() -> None:
    errors = assert_states.check_states(make_states(event_type="put"), "available")
    assert errors == [
        "event.aumrie_kitchen_door_interaction event_type is 'put', expected 'take'"
    ]


def test_unavailable_states_pass() -> None:
    states = make_states(door_state="unavailable", sensor_state="unavailable")
    assert assert_states.check_states(states, "unavailable") == []


def test_unavailable_states_reject_stale_values() -> None:
    errors = assert_states.check_states(make_states(), "unavailable")
    assert errors == [
        "entities are still available: "
        "event.aumrie_kitchen_door_interaction, sensor.aumrie_kitchen_eggs"
    ]


def test_missing_entities_fail() -> None:
    assert assert_states.check_states([], "available") == [
        "no aumrie entities were discovered"
    ]
