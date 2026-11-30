"""Concurrent callers should be bounded without dropping ordinary overlap."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from kjnlae.classifiers.local import LocalClassifier, LocalInference, LocalModelConfig


def test_second_scan_waits_for_busy_worker_within_deadline(tmp_path) -> None:
    entered = Event()
    release = Event()

    class StubClassifier(LocalClassifier):
        def _classify_locked(self, views, source, deadline):
            entered.set()
            release.wait(timeout=1)
            return LocalInference("AVAILABLE", True, score=0.1)

    classifier = StubClassifier(LocalModelConfig(tmp_path, "f" * 64, timeout=1))
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(classifier.classify_views, (), "user")
        assert entered.wait(timeout=1)
        second = pool.submit(classifier.classify_views, (), "user")
        release.set()
        assert first.result(timeout=2).status == "AVAILABLE"
        assert second.result(timeout=2).status == "AVAILABLE"


def test_full_inference_queue_returns_explicit_incomplete_status(tmp_path) -> None:
    entered = Event()
    release = Event()

    class StubClassifier(LocalClassifier):
        def _classify_locked(self, views, source, deadline):
            entered.set()
            release.wait(timeout=1)
            return LocalInference("AVAILABLE", True, score=0.1)

    classifier = StubClassifier(LocalModelConfig(tmp_path, "f" * 64, max_pending=1))
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(classifier.classify_views, (), "user")
        assert entered.wait(timeout=1)
        rejected = classifier.classify_views((), "user")
        release.set()
        assert first.result(timeout=2).status == "AVAILABLE"
    assert rejected.status == "UNAVAILABLE"
    assert not rejected.inspection_complete
    assert rejected.reason == "MODEL_BUSY"
