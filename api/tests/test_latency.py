import pytest

from scripts.latency import summarize


def test_summarize_returns_p50_and_p95_in_ms():
    p50, p95 = summarize([n / 1000 for n in range(1, 101)])  # 1..100 ms
    assert p50 == pytest.approx(50.5)
    assert p95 == pytest.approx(95.05)
