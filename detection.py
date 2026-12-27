import numpy as np
from sklearn.ensemble import IsolationForest

MIN_TRAIN = 30
WINDOW = 20


def score(training, observations):
    model = IsolationForest(random_state=42, contamination="auto")
    model.fit(training.reshape(-1, 1))
    return model.predict(observations.reshape(-1, 1)) == -1


def rolling(values, index):
    previous = values[max(0, index - WINDOW):index]
    return float(previous.mean()), float(previous.std())


def baseline(value, mean, std):
    return bool(abs(value - mean) > 3 * std)


def analyze(url, samples):
    values = np.array([row["response_time"] for row in samples])
    result = dict(url=url, count=len(samples), required=MIN_TRAIN + 1,
                  training=0, ready=False, points=[])
    if len(samples) <= MIN_TRAIN:
        return result

    split = max(MIN_TRAIN, len(samples) - 50)
    result.update(training=split, ready=True)
    flags = score(values[:split], values[split:])
    for index, flag in enumerate(flags, start=split):
        mean, std = rolling(values, index)
        result["points"].append(dict(
            **samples[index], mean=mean, std=std, anomaly=bool(flag),
            baseline=baseline(values[index], mean, std)
        ))
    return result
