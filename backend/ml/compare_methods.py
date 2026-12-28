"""
Compare three methods for every risk: logistic regression, gradient
boosting and a neural network (ANN).

Run from the project root (several minutes):
    .venv\\Scripts\\python.exe -m backend.ml.compare_methods

All three learn from the same people of the original public data and are
compared on the same people. The method and the size of the network are
judged on the validation data; the test data only gives the final scores.
The logistic regression is the model already in use. No trained model is
changed. The results go to models/trained/comparison.json.
"""

import json
import sys
import time
import warnings

from . import common  # first, because it limits the number of threads

from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import roc_auc_score
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline

from . import train_multi_disease_risk as survey
from . import train_readmission_risk as hospital


FILE = common.MODEL_DIR / "comparison.json"
# Neurons in each hidden layer.
SIZES = [(32, 16), (64, 32, 16)]
MEASURES = ("auc", "auc_95_percent_range", "accuracy", "precision", "recall",
            "f1", "specificity", "brier_score")


def network(prepare, size):
    """A neural network behind the same preparation of the inputs as the
    logistic regression. Training stops when a tenth of the training data,
    kept aside, no longer improves."""
    return make_pipeline(prepare, MLPClassifier(
        hidden_layer_sizes=size, batch_size=512, learning_rate_init=0.002,
        alpha=0.001, max_iter=40, early_stopping=True, n_iter_no_change=5,
        random_state=common.SEED))


def risk_of(model, x):
    return model.predict_proba(x)[:, 1]


def compare(x, y, parts, people, in_use, prepare, for_boosting) -> dict:
    train, validation, test = parts
    methods, sizes = {}, {}

    def score(name, model, inputs, **more):
        on_validation = risk_of(model, inputs.loc[validation])
        threshold = common.choose_threshold(y[validation], on_validation)
        measured = common.measure(
            y[test], risk_of(model, inputs.loc[test]), threshold, people)
        methods[name] = {
            "validation_auc": float(roc_auc_score(
                y[validation], on_validation)),
            "test": {key: measured[key] for key in MEASURES}, **more}

    score("logistic_regression", in_use, x)
    boosted = for_boosting(x)
    score("gradient_boosting", common.gradient_boosting().set_params(
        categorical_features="from_dtype").fit(
            boosted.loc[train], y[train]), boosted)
    best = None
    for size in SIZES:
        started = time.perf_counter()
        model = network(prepare(), size).fit(x.loc[train], y[train])
        auc = float(roc_auc_score(
            y[validation], risk_of(model, x.loc[validation])))
        sizes["-".join(map(str, size))] = auc
        if best is None or auc > best[0]:
            best = (auc, model, size, time.perf_counter() - started)
    _, model, size, seconds = best
    score("neural_network", model, x, layers=list(size),
          rounds=model[-1].n_iter_, seconds=round(seconds, 1),
          sizes_tried=sizes)
    return methods


def main() -> int:
    warnings.simplefilter("ignore", ConvergenceWarning)
    print("Reading the survey...", flush=True)
    data, _ = survey.load_data()
    parts = survey.split(data)
    results, checksums = {}, {}

    def show(name):
        row = results[name]
        print(f"{name:16}" + "  ".join(
            f"{method.replace('_', ' ')} {found['test']['auc']:.3f}"
            for method, found in row.items()), flush=True)

    print("AUC on the test data")
    for disease in survey.DISEASES:
        bundle, details = common.load(survey.model_name(disease))
        x, name = data[bundle["features"]], survey.FILES[disease]
        results[name] = compare(
            x, data[disease].astype(int), parts, parts[2].to_numpy(),
            bundle["model"],
            lambda: survey.logistic_regression(bundle["features"])[0],
            lambda x: x.assign(Smoking=x["Smoking"].map(
                {"Never": 0, "Former": 1, "Current": 2})))
        checksums[name] = details["model_sha256"]
        show(name)
    del data

    stays = hospital.load_data()
    parts = hospital.split(stays)
    bundle, details = common.load(hospital.NAME)
    results["readmission"] = compare(
        stays[bundle["features"]], stays["readmitted"], parts,
        stays.loc[parts[2], "patient"].to_numpy(), bundle["model"],
        lambda: hospital.logistic_regression(bundle["features"])[0],
        hospital.for_boosting)
    checksums["readmission"] = details["model_sha256"]
    show("readmission")

    FILE.write_text(json.dumps(
        {"models": checksums, "seed": common.SEED, "results": results},
        indent=1) + "\n", encoding="utf-8")
    print(f"Saved {FILE.relative_to(common.PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
