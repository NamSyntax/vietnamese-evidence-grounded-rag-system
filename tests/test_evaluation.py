from src.domain import Chunk
from src.evaluation.evaluator import score, summarize
from src.generation.generator import response


def test_credit_requires_a_real_source_and_the_literal_fact():
    row = {"evidence": "Thu phí 300 đồng.", "required": ["300 đồng"]}
    item = Chunk("c", "d", "v", "doc", 0, row["evidence"], ())
    result = response("answered", [(item.text, 1)], [item])
    assert score(row, "oracle", result, [item])["ok"]
    assert not score(row, "retrieved", result, [])["valid"]
    assert not score(row, "removed", result, [item])["ok"]
    assert not score(row, "oracle", {**result, "answer": "Có [1]"}, [item])["ok"]


def test_pair_denominator_excludes_infrastructure_errors():
    success = {
        "id": "x",
        "condition": "retrieved",
        "ok": True,
        "valid": True,
        "status": "answered",
        "ms": 10,
    }
    metrics = summarize([success, {"id": "x", "condition": "removed", "error": "RuntimeError"}])
    assert metrics["removed"]["errors"] == 1
    assert metrics["pairs"] == {"n": 0, "ok": 0}
