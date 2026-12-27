"""Controlled, reproducible stress test. No database access."""
import numpy as np
from sklearn.metrics import precision_recall_fscore_support

from detection import baseline, rolling, score


def evaluate():
    rng = np.random.default_rng(42)
    values = rng.normal(200, 20, 300)
    labels = np.zeros(50, dtype=bool)
    labels[[5, 12, 26, 37, 45]] = True
    values[250:] += labels * 150
    statistical = []
    for index in range(250, 300):
        mean, std = rolling(values, index)
        statistical.append(baseline(values[index], mean, std))

    metrics = {}
    for name, predictions in [
        ("Isolation Forest", score(values[:250], values[250:])),
        ("Rolling 3 sigma", statistical),
    ]:
        precision, recall, f1, _ = precision_recall_fscore_support(
            labels, predictions, average="binary", zero_division=0
        )
        metrics[name] = (precision, recall, f1)
        print(f"{name}: precision={precision:.3f} recall={recall:.3f} F1={f1:.3f}")
    return metrics


if __name__ == "__main__":
    evaluate()
