from collections import Counter


class RetrievalMetrics:
    def __init__(self) -> None:
        self.counters: Counter[str] = Counter()
        self.latency_ms: Counter[str] = Counter()

    def record(self, name: str, *, duration_ms: float | None = None) -> None:
        self.counters[name] += 1
        if duration_ms is not None:
            self.latency_ms[name] += round(duration_ms)


retrieval_metrics = RetrievalMetrics()
