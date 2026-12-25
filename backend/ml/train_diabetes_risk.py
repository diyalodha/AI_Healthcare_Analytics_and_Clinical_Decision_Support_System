"""
Train and test the diabetes risk model.

First version, kept as a record: train_multi_disease_risk.py replaces it.

Run from the project root (about 1 minute):
    .venv\\Scripts\\python.exe -m backend.ml.train_diabetes_risk

Data: CDC Diabetes Health Indicators (https://doi.org/10.24432/C53919),
real survey answers from 253,680 people. No rows are invented, copied or
rebalanced, and the synthetic project database is not used.

The model estimates whether a person already has prediabetes or diabetes.
It does not predict who will develop it, and it is not for clinical use.

Two sets of inputs are compared:
    app   the 7 inputs that a patient record in this project can supply
    full  all 21 survey answers, to show what the other 14 would add
Only the "app" model is saved. An existing model is never overwritten.
"""

import sys

from . import common  # first, because it limits the number of threads

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import (
    OneHotEncoder, SplineTransformer, StandardScaler,
)


NAME = "diabetes_risk_v1"
DATA_FILE = common.DATA_DIR / "uci_891_diabetes/data.csv"
DATA_SHA256 = (
    "9f71fda9d4ae5f4878c99b9233b6a16accfa9a17c194116a6b78100540934964"
)
TARGET = "Diabetes_binary"
APP_FEATURES = [
    "HighBP", "Stroke", "HeartDiseaseorAttack", "Smoker", "Sex", "Age", "BMI",
]
# The risk curve bends at these BMI values and stays level outside them.
# Without the upper limit, a few unlikely answers (BMI 70 to 98, probably
# typing errors) would make risk fall for people with a very high BMI.
BMI_POINTS = np.array([[18], [25], [30], [35], [45]])


def load_data() -> pd.DataFrame:
    common.check_file(DATA_FILE, DATA_SHA256)
    data = pd.read_csv(DATA_FILE, dtype="int32")
    if data.isna().any().any() or data["ID"].duplicated().any():
        raise SystemExit("STOPPED: missing values or repeated IDs.")
    return data


def logistic_regression(features: list[str]):
    """No class weights, so the probabilities keep the real rate."""
    others = [f for f in features if f not in ("Age", "BMI")]
    return make_pipeline(
        ColumnTransformer([
            # Risk does not rise in a straight line with age or BMI.
            ("age", OneHotEncoder(sparse_output=False), ["Age"]),
            ("bmi", SplineTransformer(knots=BMI_POINTS), ["BMI"]),
            ("others", StandardScaler(), others),
        ]),
        LogisticRegression(max_iter=1000),
    )


def split(y: pd.Series):
    """60% to train, 20% to choose the threshold, 20% for the final score."""
    train, rest = train_test_split(
        y.index, test_size=0.4, stratify=y, random_state=common.SEED)
    validation, test = train_test_split(
        rest, test_size=0.5, stratify=y[rest], random_state=common.SEED)
    return train, validation, test


def main() -> int:
    common.stop_if_saved(NAME)
    data = load_data()
    y = data[TARGET]
    train, validation, test = split(y)
    print(f"{len(data):,} people: {len(train):,} train, "
          f"{len(validation):,} validation, {len(test):,} test")

    folds = StratifiedKFold(5, shuffle=True, random_state=common.SEED)
    results = {}
    for label, features in (
        ("full", [c for c in data if c not in ("ID", TARGET)]),
        ("app", APP_FEATURES),
    ):
        x = data[features]
        scores = {
            name: common.cross_validate(m, x.loc[train], y[train], folds)
            for name, m in (
                ("logistic_regression", logistic_regression(features)),
                ("gradient_boosting", common.gradient_boosting()))
        }
        # Used even if slightly weaker, because it can be explained exactly.
        model = logistic_regression(features).fit(x.loc[train], y[train])
        threshold = common.choose_threshold(
            y[validation], model.predict_proba(x.loc[validation])[:, 1])
        risk = model.predict_proba(x.loc[test])[:, 1]
        results[label] = {
            "features": features, "model_used": "logistic_regression",
            "cross_validation_auc": scores, "threshold": threshold,
            "test": common.measure(y[test], risk, threshold,
                                   test.to_numpy()),
        }
        common.print_results(f"{label.upper()} MODEL", results[label])

    # The app model was trained last, so its values are still here.
    sex = x.loc[test, "Sex"].map({0: "Female", 1: "Male"})
    age = pd.cut(x.loc[test, "Age"], [0, 5, 9, 13],
                 labels=["18-44", "45-64", "65+"]).astype(str)
    bundle = common.make_bundle(NAME, model, x.loc[train], y[train])
    results["app"].update(
        calibration=common.calibration(y[test], risk),
        groups=[row for labels in (sex, age)
                for row in common.by_group(labels, y[test], risk, threshold)],
        levels=common.by_level(y[test], risk, bundle),
        importance=common.overall_importance(bundle, x.loc[test]),
    )
    common.print_details(results["app"])

    common.save(NAME, bundle, {
        "target": "Has prediabetes or diabetes (self-reported)",
        "data": {
            "name": "CDC Diabetes Health Indicators",
            "doi": "10.24432/C53919", "sha256": DATA_SHA256,
            "file": DATA_FILE.relative_to(common.PROJECT_ROOT).as_posix(),
            "rows": len(data), "rows_used": len(data), "train": len(train),
            "validation": len(validation), "test": len(test),
        },
        "input_range": {"BMI": [int(data["BMI"].min()),
                                int(data["BMI"].max())]},
        "results": results,
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
