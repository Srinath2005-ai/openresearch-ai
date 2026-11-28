"""Contract tests for the machine-readable OSMR benchmark assets."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_DIR = ROOT / "benchmarks" / "osmr"


def _load_json(filename: str) -> dict[str, object]:
    return json.loads((BENCHMARK_DIR / filename).read_text(encoding="utf-8"))


def test_protocol_does_not_presuppose_a_biological_conclusion() -> None:
    protocol = _load_json("benchmark_protocol.json")

    assert protocol["status"] == "draft"
    neutrality = str(protocol["neutrality_statement"]).lower()
    assert "does not assume" in neutrality
    assert "causal" in neutrality
    assert "therapeutically actionable" in neutrality


def test_rubric_weights_sum_to_one_hundred_and_gates_are_core() -> None:
    rubric = _load_json("evaluation_rubric.json")
    dimensions = rubric["dimensions"]
    assert isinstance(dimensions, list)
    assert sum(int(item["weight"]) for item in dimensions) == 100

    gate = rubric["acceptance_gate"]
    assert gate["minimum_overall_score"] == 80
    assert set(gate["core_dimensions"]) == {
        "citation_accuracy",
        "critical_appraisal",
        "provenance_reproducibility",
        "scientific_calibration",
    }


def test_source_manifest_template_is_empty_and_matches_schema_version() -> None:
    manifest = _load_json("source_manifest.template.json")
    schema = _load_json("source_manifest.schema.json")

    assert manifest["manifest_version"] == schema["properties"]["manifest_version"]["const"]
    assert manifest["sources"] == []
    assert manifest["evidence_cutoff_date"] is None
    assert "source" in schema["$defs"]
    assert schema["additionalProperties"] is False


def test_optional_workstreams_have_explicit_entry_gates() -> None:
    protocol = _load_json("benchmark_protocol.json")
    workstreams = protocol["workstreams"]
    optional_or_conditional = [
        item for item in workstreams if item["required"] in ("conditional", "optional")
    ]

    assert optional_or_conditional
    assert all(item.get("entry_gate") for item in optional_or_conditional)
