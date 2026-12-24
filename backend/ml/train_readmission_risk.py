"""
Train and test the readmission risk model.

Run from the project root (about 1 minute):
    .venv\\Scripts\\python.exe -m backend.ml.train_readmission_risk

Data: Diabetes 130-US Hospitals, 1999-2008
(https://doi.org/10.24432/C5230J, CC BY 4.0), 101,766 real hospital stays
of patients with diabetes. No rows are invented, copied or rebalanced, and
the synthetic project database is not used.

The model estimates whether a patient with diabetes will be readmitted
within 30 days of leaving hospital. It is not for clinical use.

Left out: patients who died or left for hospice care (they cannot be, or
are not expected to be, readmitted) and 3 stays with unknown gender.
All stays of a patient are kept in the same group (train, validation or
test); otherwise the model would be tested on patients it already knows.

Two sets of inputs are compared:
    app   the 5 inputs that a patient record in this project can supply
    full  the other hospital information as well, except race and insurance
Only the "app" model is saved. An existing model is never overwritten.
"""

import sys

from . import common  # first, because it limits the number of threads

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import (
    OneHotEncoder, SplineTransformer, StandardScaler,
)


NAME = "readmission_risk_v1"
DATA_FILE = common.DATA_DIR / "uci_296_readmission/diabetic_data.csv"
DATA_SHA256 = (
    "0689e7ec031237dc63031b938805c48377748761a3b26acab621567afa24df97"
)
DIED_OR_HOSPICE = ["11", "13", "14", "19", "20", "21"]
APP_FEATURES = ["Age", "Sex", "Emergency", "DaysInHospital",
                "PriorInpatient"]
NUMBERS = ["num_lab_procedures", "num_procedures", "num_medications",
           "number_outpatient", "number_emergency", "number_diagnoses"]
CATEGORIES = ["admission_type_id", "discharge_disposition_id",
              "admission_source_id", "medical_specialty", "max_glu_serum",
              "A1Cresult", "insulin", "metformin", "change", "diabetesMed",
              "main_diagnosis"]
# Earlier stays are counted up to this number; more are very rare.
MOST_PRIOR_STAYS = 5
DAYS_POINTS = np.array([[1], [3], [6], [10], [14]])


def diagnosis_group(code: str) -> str:
    """Broad ICD-9 groups, as in the study that published the data
    (Strack et al., 2014, https://doi.org/10.1155/2014/781670)."""
    if code == "?" or code[0] in "EV":
        return "other"
    number = int(float(code))
    if number == 250:
        return "diabetes"
    for name, first, last, extra in (
        ("circulatory", 390, 459, 785), ("respiratory", 460, 519, 786),
        ("digestive", 520, 579, 787), ("genitourinary", 580, 629, 788),
        ("injury", 800, 999, None), ("musculoskeletal", 710, 739, None),
        ("neoplasms", 140, 239, None),
    ):
        if first <= number <= last or number == extra:
            return name
    return "other"


def load_data() -> pd.DataFrame:
    """Return one row per usable stay, with readable inputs."""
    common.check_file(DATA_FILE, DATA_SHA256)
    raw = pd.read_csv(DATA_FILE, dtype=str, keep_default_na=False)
    if raw["encounter_id"].duplicated().any():
        raise SystemExit("STOPPED: repeated stays.")
    raw = raw[~raw["discharge_disposition_id"].isin(DIED_OR_HOSPICE)
              & raw["gender"].isin(["Female", "Male"])]

    data = pd.DataFrame({
        "patient": raw["patient_nbr"],
        "readmitted": (raw["readmitted"] == "<30").astype(int),
        # "[70-80)" becomes 70.
        "Age": raw["age"].str.extract(r"\[(\d+)-")[0].astype(int),
        "Sex": (raw["gender"] == "Male").astype(int),
        # 1 emergency, 7 trauma; 5, 6 and 8 mean not recorded.
        "Emergency": raw["admission_type_id"].map(
            {"1": "yes", "7": "yes", "2": "no", "3": "no", "4": "no"}
        ).fillna("unknown"),
        "DaysInHospital": raw["time_in_hospital"].astype(int),
        "PriorInpatient": raw["number_inpatient"].astype(int).clip(
            upper=MOST_PRIOR_STAYS),
    })
    for column in NUMBERS:
        data[column] = raw[column].astype(int)
    raw["main_diagnosis"] = raw["diag_1"].map(diagnosis_group)
    for column in CATEGORIES:
        data[column] = raw[column].astype("category")
    return data.reset_index(drop=True)


def logistic_regression(features: list[str]):
    """No class weights, so the probabilities keep the real rate."""
    known = OneHotEncoder(sparse_output=False)
    parts = [
        ("groups", known, ["Age", "Emergency", "PriorInpatient"]),
        ("days", SplineTransformer(knots=DAYS_POINTS, degree=1),
         ["DaysInHospital"]),
        ("sex", StandardScaler(), ["Sex"]),
    ]
    if len(features) > len(APP_FEATURES):
        parts += [
            ("numbers", StandardScaler(), NUMBERS),
            ("categories", OneHotEncoder(
                sparse_output=False, min_frequency=100,
                handle_unknown="infrequent_if_exist"), CATEGORIES),
        ]
    return make_pipeline(ColumnTransformer(parts),
                         LogisticRegression(max_iter=2000))


def split(data: pd.DataFrame):
    """60% / 20% / 20% of patients, never of single stays."""
    first = GroupShuffleSplit(1, test_size=0.4, random_state=common.SEED)
    train, rest = next(first.split(data, groups=data["patient"]))
    second = GroupShuffleSplit(1, test_size=0.5, random_state=common.SEED)
    left = data.iloc[rest]
    validation, test = next(second.split(left, groups=left["patient"]))
    return data.index[train], left.index[validation], left.index[test]


def for_boosting(x: pd.DataFrame) -> pd.DataFrame:
    return x.assign(Emergency=x["Emergency"].map(
        {"yes": 1.0, "no": 0.0, "unknown": np.nan}))


def main() -> int:
    common.stop_if_saved(NAME)
    data = load_data()
    y = data["readmitted"]
    train, validation, test = split(data)
    print(f"{len(data):,} stays of {data['patient'].nunique():,} patients: "
          f"{len(train):,} train, {len(validation):,} validation, "
          f"{len(test):,} test")

    folds = list(StratifiedGroupKFold(
        5, shuffle=True, random_state=common.SEED
    ).split(data.loc[train], y[train], data.loc[train, "patient"]))
    results = {}
    for label, features in (("full", APP_FEATURES + NUMBERS + CATEGORIES),
                            ("app", APP_FEATURES)):
        x = data[features]
        boosting = common.gradient_boosting().set_params(
            categorical_features="from_dtype")
        scores = {
            "logistic_regression": common.cross_validate(
                logistic_regression(features), x.loc[train], y[train], folds),
            "gradient_boosting": common.cross_validate(
                boosting, for_boosting(x.loc[train]), y[train], folds),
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
                                   data.loc[test, "patient"].to_numpy()),
        }
        common.print_results(f"{label.upper()} MODEL", results[label])

    # The app model was trained last, so its values are still here.
    sex = x.loc[test, "Sex"].map({0: "Female", 1: "Male"})
    age = pd.cut(x.loc[test, "Age"], [-1, 40, 60, 90],
                 labels=["0-49", "50-69", "70+"]).astype(str)
    bundle = common.make_bundle(NAME, model, x.loc[train], y[train])
    results["app"].update(
        calibration=common.calibration(y[test], risk),
        groups=[row for labels in (sex, age)
                for row in common.by_group(labels, y[test], risk, threshold)],
        levels=common.by_level(y[test], risk, bundle["average_risk"]),
        importance=common.overall_importance(bundle, x.loc[test]),
    )
    common.print_details(results["app"])

    common.save(bundle, {
        "target": "Readmitted within 30 days of leaving hospital",
        "data": {
            "name": "Diabetes 130-US Hospitals 1999-2008",
            "doi": "10.24432/C5230J", "sha256": DATA_SHA256,
            "file": DATA_FILE.relative_to(common.PROJECT_ROOT).as_posix(),
            "rows": 101766, "rows_used": len(data), "train": len(train),
            "validation": len(validation), "test": len(test),
        },
        "input_range": {"DaysInHospital": [1, 14]},
        "results": results,
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
