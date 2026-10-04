import pytest

import app.metrics.registry as registry
from app.metrics.context import MetricContext
from app.metrics.registry import MetricUnavailableError, register_metric, run_all


def make_context() -> MetricContext:
    return {
        "holdings": [],
        "weighted": [],
        "etf_usd_exposure": {},
        "total_usd_exposure": 0.0,
        "issues": [],
        "asset_classes": {},
        "equity_holdings": {},
    }


@pytest.fixture
def empty_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(registry, "_REGISTRY", {})


def test_register_metric_with_a_duplicate_name_raises_value_error(empty_registry: None) -> None:
    register_metric("foo")(lambda ctx: {"foo": 1})

    with pytest.raises(ValueError, match="A metric named 'foo' is already registered"):
        register_metric("foo")(lambda ctx: {"foo": 2})


def test_run_all_merges_fragments_from_multiple_successful_metrics(empty_registry: None) -> None:
    register_metric("foo")(lambda ctx: {"foo": 1})
    register_metric("bar")(lambda ctx: {"bar": 2})

    enriched, status = run_all(make_context())

    assert enriched == {"foo": 1, "bar": 2}
    assert status == {"foo": {"available": True}, "bar": {"available": True}}


def test_run_all_isolates_a_failing_metric_without_affecting_the_others(empty_registry: None) -> None:
    def failing(ctx: MetricContext) -> dict:
        raise MetricUnavailableError("boom")

    register_metric("bad")(failing)
    register_metric("good")(lambda ctx: {"good": 1})

    enriched, status = run_all(make_context())

    assert enriched == {"good": 1}
    assert status == {
        "bad": {"available": False, "reason": "boom"},
        "good": {"available": True},
    }


@pytest.mark.parametrize("exc", [TypeError("secret internal detail"), ValueError("secret internal detail")])
def test_run_all_hides_the_text_of_an_unexpected_exception(empty_registry: None, exc: Exception) -> None:
    def unexpected(ctx: MetricContext) -> dict:
        raise exc

    register_metric("bad")(unexpected)

    _, status = run_all(make_context())

    assert status["bad"]["available"] is False
    assert "secret internal detail" not in status["bad"]["reason"]
