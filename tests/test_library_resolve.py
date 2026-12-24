# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""resolve_model_commands: series commands + model override / null / patch."""

from ola.library import Library, resolve_model_commands


def _series():
    return {
        "common_scpi_commands": {
            "set_a": {"set": {"syntax": "A {value}"}, "parameters": {"value": {"type": "float"}}},
            "set_b": {
                "set": {"syntax": "B {mode}"},
                "parameters": {"mode": {"type": "string", "values": ["X", "Y"]}},
            },
            "set_c": {"set": {"syntax": "C"}},
            "set_d": {"set": {"syntax": "D"}},
        }
    }


def test_override_remove_patch():
    model = {
        "id": "M",
        "scpi_commands": {
            "set_a": {"set": {"syntax": "A2 {value}"}, "parameters": {"value": {"type": "float"}}},
            "set_b": {"patch": {"parameters": {"mode": {"values": ["X", "Y", "Z"]}}}},
            "set_c": None,
            "set_x": {"patch": {"set": {"syntax": "ignored"}}},
        },
    }
    series = _series()
    out = resolve_model_commands(series, model)
    assert out["set_a"]["set"]["syntax"] == "A2 {value}"
    assert out["set_b"]["set"]["syntax"] == "B {mode}"
    assert out["set_b"]["parameters"]["mode"] == {"type": "string", "values": ["X", "Y", "Z"]}
    assert "set_c" not in out
    assert out["set_d"] == {"set": {"syntax": "D"}}
    assert "set_x" not in out
    assert series["common_scpi_commands"]["set_b"]["parameters"]["mode"]["values"] == ["X", "Y"]


def test_driver_definition_replaces():
    model = {"id": "M", "scpi_commands": {"set_a": {"driver": {"function": "f"}}}}
    out = resolve_model_commands(_series(), model)
    assert out["set_a"] == {"driver": {"function": "f"}}


def test_library_find_model():
    lib = Library({"cat": [{"series_id": "S", **_series(), "models": [{"id": "M"}]}]})
    ref = lib.find_model("M")
    assert ref.category == "cat" and ref.series["series_id"] == "S"
    assert lib.find_model("nope") is None
    assert "set_a" in lib.commands("M")


def test_serial_settings_from_the_interface_block():
    model = {
        "id": "M",
        "interface": {
            "supported_connection_types": [
                {"type": "GPIB"},
                {
                    "type": "SERIAL",
                    "transports": [
                        {
                            "kind": "serial",
                            "baud": 9600,
                            "flow_control": "dtr_dsr",
                            "factory_defaults": True,
                        }
                    ],
                },
            ]
        },
    }
    lib = Library({"cat": [{"series_id": "S", **_series(), "models": [model, {"id": "N"}]}]})
    assert lib.serial_settings("M") == {"baud": 9600, "flow_control": "dtr_dsr"}
    assert lib.serial_settings("N") == {} and lib.serial_settings("nope") == {}


def _spoil(value):
    """Change everything that can be changed in a plan, in place."""
    if isinstance(value, dict):
        for item in list(value.values()):
            _spoil(item)
        value["spoiled"] = True
    elif isinstance(value, list):
        for item in value:
            _spoil(item)
        value.append("spoiled")


def test_the_shared_definitions_stay_as_in_the_file():
    """Every call without arguments of every model: planning it, and changing the plan, leaves
    the resolved commands and the loaded library as they were."""
    import copy

    from ola.call_errors import CallError
    from ola.call_planner import plan_call

    library = Library.load("Instruments_LIB/instruments_lib.json")
    before = copy.deepcopy(library.categories)
    models = [
        m["id"] for ss in library.categories.values() for s in ss for m in s.get("models", [])
    ]
    args = {"channel_number": 1, "value": 1.0, "state": True}
    planned = 0
    for model_id in models:
        ref = library.find_model(model_id)
        calls = (library.schema(ref.category) or {}).get("calls", {})
        fresh = library.commands(model_id)
        for call in fresh:
            wanted = {k: v for k, v in args.items() if k in calls.get(call, {}).get("args", {})}
            try:
                plan = plan_call(library, model_id, call, wanted)
            except CallError:
                continue
            planned += 1
            for part in (plan.steps, plan.response, plan.parse, plan.logical_args, plan.result):
                _spoil(part)
        assert {c: library.definition(ref, c) for c in fresh} == fresh, model_id
    assert planned > len(models) and library.categories == before


def test_a_definition_follows_the_model_it_is_asked_for():
    library = Library({"cat": [{"series_id": "S", **_series(), "models": [{"id": "M"}]}]})
    ref = library.find_model("M")
    call = next(iter(library.commands("M")))
    assert library.definition(ref, call) is library.definition(ref, call)  # resolved once
    assert library.definition(ref, "no_such_call") is None
    library.categories = {
        "cat": [
            {"series_id": "S", **_series(), "models": [{"id": "M", "scpi_commands": {call: None}}]}
        ]
    }
    assert library.definition(library.find_model("M"), call) is None  # not the old model's
