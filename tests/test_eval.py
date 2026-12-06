from evals.run_eval import run


def test_seed_retrieval_quality_baseline():
    report = run()
    summary = report["summary"]
    assert summary["recall_at_5"] >= 0.9
    assert summary["mrr"] >= 0.8
    assert summary["keyword_hit_rate"] >= 0.9
