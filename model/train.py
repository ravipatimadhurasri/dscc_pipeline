import json
from pathlib import Path
from statistics import median
from time import perf_counter

from joblib import dump
from sklearn.datasets import load_iris
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

VERSION = "1.0.0"


def main():
    iris = load_iris()
    x_train, x_test, y_train, y_test = train_test_split(
        iris.data, iris.target, stratify=iris.target, test_size=0.2, random_state=42
    )
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    report = {"version": VERSION, "test_rows": len(y_test), "seed": 42}
    for name, classifier in [
        ("baseline", DummyClassifier(strategy="most_frequent")),
        ("model", model),
    ]:
        predictions = classifier.fit(x_train, y_train).predict(x_test)
        report[name] = {
            "accuracy": accuracy_score(y_test, predictions),
            "macro_f1": f1_score(y_test, predictions, average="macro"),
        }
    timings = []
    for _ in range(100):
        start = perf_counter()
        model.predict_proba(x_test[:1])
        timings.append((perf_counter() - start) * 1000)
    report["median_inference_ms"] = median(timings)
    directory = Path(__file__).resolve().parent
    artifact = directory / f"model-{VERSION}.joblib"
    dump((model, iris.target_names.tolist()), artifact, compress=3)
    report["artifact_bytes"] = artifact.stat().st_size
    output = json.dumps(report, indent=2) + "\n"
    (directory / "evaluation.json").write_text(output, encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
