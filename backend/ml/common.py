"""Shared by the training scripts: data check, scoring, explaining, saving."""

import hashlib
import json
import os
from datetime import date
from importlib.metadata import version
from pathlib import Path

# Set before numpy loads: fewer threads need much less memory.
os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import (
    average_precision_score, brier_score_loss, confusion_matrix, log_loss,
    roc_auc_score,
)
from sklearn.model_selection import cross_val_score


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "datasets/external"
MODEL_DIR = PROJECT_ROOT / "models/trained"
SEED = 42
# The threshold is chosen to find at least this share of the real cases,
# because in screening a missed case matters most.
TARGET_RECALL = 0.75


def check_file(path: Path, sha256: str) -> None:
    """Prove that a data file is exactly the one downloaded from UCI."""
    if not path.exists():
        raise SystemExit(f"STOPPED: {path} was not found. See "
                         "documentation/AI_Model_Documentation.md.")
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
        raise SystemExit(f"STOPPED: {path.name} is not the original file.")


def gradient_boosting() -> HistGradientBoostingClassifier:
    """The stronger but harder to explain model used for comparison."""
    return HistGradientBoostingClassifier(
        learning_rate=0.05, max_iter=200, max_leaf_nodes=15,
        min_samples_leaf=100, random_state=SEED)


def cross_validate(model, x, y, folds) -> float:
    return float(cross_val_score(
        model, x, y, cv=folds, scoring="roc_auc").mean())


def choose_threshold(y: pd.Series, risk: np.ndarray) -> float:
    """The highest threshold that still reaches TARGET_RECALL."""
    return float(np.quantile(risk[y == 1], 1 - TARGET_RECALL,
                             method="lower"))


def auc_range(y: np.ndarray, risk: np.ndarray, groups: np.ndarray,
              rounds=200) -> list[float]:
    """95% confidence interval for the AUC. Whole people are resampled,
    because several stays of one patient are not independent."""
    random = np.random.default_rng(SEED)
    _, codes = np.unique(groups, return_inverse=True)
    values = []
    for _ in range(rounds):
        times = np.bincount(random.integers(0, codes.max() + 1,
                                            codes.max() + 1),
                            minlength=codes.max() + 1)
        values.append(roc_auc_score(y, risk, sample_weight=times[codes]))
    return [float(v) for v in np.percentile(values, [2.5, 97.5])]


def measure(y: pd.Series, risk: np.ndarray, threshold: float,
            groups: np.ndarray) -> dict:
    tn, fp, fn, tp = confusion_matrix(y, risk >= threshold).ravel().tolist()
    recall, precision = tp / (tp + fn), tp / (tp + fp)
    return {
        "rows": len(y),
        "actual_rate": float(y.mean()),
        "auc": float(roc_auc_score(y, risk)),
        "auc_95_percent_range": auc_range(y.to_numpy(), risk, groups),
        "average_precision": float(average_precision_score(y, risk)),
        "log_loss": float(log_loss(y, risk)),
        "brier_score": float(brier_score_loss(y, risk)),
        "brier_score_if_always_average": float(y.mean() * (1 - y.mean())),
        "recall": recall,
        "precision": precision,
        "f1": 2 * recall * precision / (recall + precision),
        "specificity": tn / (tn + fp),
        "accuracy": (tp + tn) / len(y),
        "accuracy_if_always_no": float(1 - y.mean()),
        "flagged": (tp + fp) / len(y),
        "confusion": {"true_positive": tp, "false_positive": fp,
                      "true_negative": tn, "false_negative": fn},
    }


def calibration(y: pd.Series, risk: np.ndarray) -> list[dict]:
    """Compare predicted risk with the real share, in ten equal groups."""
    table = pd.DataFrame({"risk": risk, "real": y.to_numpy()})
    groups = table.groupby(pd.qcut(risk, 10, duplicates="drop"),
                           observed=True)
    return [{"rows": len(g), "predicted": float(g["risk"].mean()),
             "actual": float(g["real"].mean())} for _, g in groups]


def by_group(labels: pd.Series, y, risk, threshold) -> list[dict]:
    """Check that the model works for each group of people."""
    rows = []
    for label in sorted(labels.unique()):
        mask = (labels == label).to_numpy()
        real, flagged = y[mask], risk[mask] >= threshold
        rows.append({
            "group": label, "rows": int(mask.sum()),
            "actual_rate": float(real.mean()),
            "auc": float(roc_auc_score(real, risk[mask])),
            "recall": float(flagged[real == 1].mean()),
            "flagged": float(flagged.mean()),
        })
    return rows


def risk_level(risk: np.ndarray, bundle: dict) -> np.ndarray:
    """Use the model's own limits for Medium and High. Without them, Medium
    is the average risk in the real training data and High is twice that."""
    average = bundle["average_risk"]
    medium, high = bundle.get("cutoffs", (average, 2 * average))
    return np.select([risk >= high, risk >= medium],
                     ["High", "Medium"], "Low")


def by_level(y: pd.Series, risk: np.ndarray, bundle: dict) -> list[dict]:
    """The real rate at each level, to show that the levels mean something."""
    levels = risk_level(risk, bundle)
    return [{"level": name, "rows": int((levels == name).sum()),
             "share": float((levels == name).mean()),
             "actual_rate": float(y[levels == name].mean())}
            for name in ("Low", "Medium", "High")]


# ------------------------------------------------------------
# Explanations
# ------------------------------------------------------------

def input_of_each_column(model, features: list[str]) -> np.ndarray:
    """Name the original input behind every column the model uses."""
    names = []
    for _, transformer, columns in model[0].transformers_:
        for column, made in zip(columns, columns_made(transformer, columns)):
            names += [column] * made
    if set(names) != set(features):
        raise ValueError("The model's inputs do not match.")
    return np.array(names)


def columns_made(transformer, columns: list[str]) -> list[int]:
    if hasattr(transformer, "categories_"):
        return [len(c) for c in transformer.categories_]
    if hasattr(transformer, "bsplines_"):
        return [transformer.n_features_out_ // len(columns)] * len(columns)
    return [1] * len(columns)


def explain(bundle: dict, x: pd.DataFrame) -> pd.DataFrame:
    """SHAP values: how much each input moved each prediction.

    For logistic regression they can be calculated exactly: a coefficient
    times the difference from the average training row. Values are
    log-odds; positive raises the risk. Added to the average, they give
    exactly the model's prediction.
    """
    model = bundle["model"]
    z = np.asarray(model[0].transform(x[bundle["features"]]))
    parts = (z - bundle["average_row"]) * model[-1].coef_[0]
    names = input_of_each_column(model, bundle["features"])
    return pd.DataFrame(
        {f: parts[:, names == f].sum(axis=1) for f in bundle["features"]},
        index=x.index)


def make_bundle(name: str, model, x: pd.DataFrame, y: pd.Series) -> dict:
    """The trained model and what is needed to use and explain it."""
    return {
        "name": name, "model": model, "features": list(x),
        "average_risk": float(y.mean()),
        "average_row": np.asarray(model[0].transform(x)).mean(axis=0),
    }


def overall_importance(bundle: dict, x: pd.DataFrame) -> dict:
    """Average size of each input's effect, as a share of the total."""
    size = explain(bundle, x).abs().mean().sort_values(ascending=False)
    return {k: float(v) for k, v in (size / size.sum()).items()}


# ------------------------------------------------------------
# Saving and printing
# ------------------------------------------------------------

def stop_if_saved(name: str) -> None:
    if any((MODEL_DIR / f"{name}.{e}").exists() for e in ("joblib", "json")):
        raise SystemExit(f"STOPPED: {name} already exists. Nothing was "
                         "changed.")


def save(name: str, bundle: dict, details: dict) -> None:
    """Save a model and its results; the name may include a folder."""
    model_file = MODEL_DIR / f"{name}.joblib"
    model_file.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, model_file)
    details = {
        "name": name, "trained_on": date.today().isoformat(),
        "not_for_clinical_use": True, "seed": SEED,
        "packages": {p: version(p) for p in (
            "scikit-learn", "pandas", "numpy", "joblib")},
        **details,
        "model_sha256": hashlib.sha256(model_file.read_bytes()).hexdigest(),
    }
    (MODEL_DIR / f"{name}.json").write_text(
        json.dumps(details, indent=2) + "\n", encoding="utf-8")
    print(f"Saved models/trained/{name}.joblib and .json")


def load(name: str) -> tuple[dict, dict]:
    """Return a saved model and its details, checking they belong together."""
    path = MODEL_DIR / f"{name}.joblib"
    if not path.exists():
        raise SystemExit(f"STOPPED: {path.name} was not found. Train the "
                         "model first.")
    details = json.loads(path.with_suffix(".json").read_text("utf-8"))
    if (hashlib.sha256(path.read_bytes()).hexdigest()
            != details["model_sha256"]):
        raise SystemExit(f"STOPPED: {path.name} does not match its results "
                         "file.")
    return joblib.load(path), details


def print_results(title: str, result: dict) -> None:
    test = result["test"]
    low, high = test["auc_95_percent_range"]
    print(f"\n{title} ({len(result['features'])} inputs)")
    for name, score in result["cross_validation_auc"].items():
        print(f"  {name:20} cross-validation AUC {score:.3f}"
              f"{'  <- used' if name == result['model_used'] else ''}")
    print(f"  Test AUC     {test['auc']:.3f} "
          f"(95% range {low:.3f} to {high:.3f})")
    print(f"  Recall       {test['recall']:.1%}")
    print(f"  Precision    {test['precision']:.1%} (actual rate "
          f"{test['actual_rate']:.1%})")
    print(f"  Specificity  {test['specificity']:.1%}")
    print(f"  Accuracy     {test['accuracy']:.1%} (always answering no: "
          f"{test['accuracy_if_always_no']:.1%})")


def print_details(result: dict) -> None:
    print("\nAPP MODEL: predicted and actual rate")
    for row in result["calibration"]:
        print(f"  {row['rows']:6,} rows  predicted {row['predicted']:6.1%}"
              f"  actual {row['actual']:6.1%}")
    print("\nAPP MODEL: risk levels")
    for row in result["levels"]:
        print(f"  {row['level']:7} {row['share']:6.1%} of rows  actual rate "
              f"{row['actual_rate']:6.1%}")
    print("\nAPP MODEL: by group")
    for row in result["groups"]:
        print(f"  {row['group']:7} AUC {row['auc']:.3f}  recall "
              f"{row['recall']:6.1%}  actual rate {row['actual_rate']:6.1%}"
              f"  flagged {row['flagged']:6.1%}")
    print("\nAPP MODEL: importance of each input (SHAP)")
    for name, share in result["importance"].items():
        print(f"  {name:22}{share:6.1%}")
