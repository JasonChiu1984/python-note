"""The NodeId teaching splitter preserves identifier fields, not payload validity."""
import runpy
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_opcua_deep_dive/example.py"
parse_nodeid = runpy.run_path(str(EXAMPLE))["parse_nodeid"]


def test_standard_namespace_accepts_all_identifier_kinds():
    for kind, payload in (
        ("i", "13"),
        ("s", "水;Pump"),
        ("g", "09087e75-8e5e-499b-954f-f2a9603db28a"),
        ("b", "QQ=="),
    ):
        assert parse_nodeid(f"{kind}={payload}") == {
            "ns": 0, "kind": kind, "id": payload,
        }


def test_prefixed_identifier_retains_payload_and_encoded_uri():
    assert parse_nodeid("ns=2;s=AHU01;SAT") == {
        "ns": 2, "nsu": None, "kind": "s", "id": "AHU01;SAT",
    }
    assert parse_nodeid("nsu=tag:acme.com,2023:schemas:data#off%3B;b=QQ==") == {
        "ns": None, "nsu": "tag:acme.com,2023:schemas:data#off%3B", "kind": "b", "id": "QQ==",
    }


def test_bare_tag_is_not_a_nodeid_field():
    try:
        parse_nodeid("AHU01.SAT")
    except ValueError:
        return
    raise AssertionError("bare tag was accepted")
