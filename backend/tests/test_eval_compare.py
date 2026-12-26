from evaluation.compare import compare_runs


def test_compare_runs_delta():
    b = {"metrics": {"faithfulness": 0.5, "answer_relevancy": 0.6, "context_precision": None, "context_recall": 0.4}, "config": {"chunk_target_tokens": 400}}
    m = {"metrics": {"faithfulness": 0.6, "answer_relevancy": 0.55, "context_precision": 0.7, "context_recall": 0.5}, "config": {"chunk_target_tokens": 200}}
    c = compare_runs(b, m, "chunk_target_tokens")
    assert c["delta"]["faithfulness"] == 0.1 and c["delta"]["answer_relevancy"] == -0.05 and c["delta"]["context_precision"] is None
    assert (c["baseline_value"], c["modified_value"]) == (400, 200)
