"""Machine learning tests. They need no database and no downloaded data;
the numbers below are made up only to test the code."""

from collections import Counter
from datetime import date

import numpy as np
import pandas as pd
import pytest

from backend.ml import common, predict_patients as predictions
from backend.ml import train_diabetes_risk as diabetes
from backend.ml import train_readmission_risk as readmission


DETAILS = {"input_range": {"BMI": [12, 98], "DaysInHospital": [1, 14]}}


@pytest.fixture(scope="module")
def bundle():
    """A small model with a known pattern: risk rises with BMI."""
    random = np.random.default_rng(1)
    x = pd.DataFrame({f: random.integers(0, 2, 3000)
                      for f in diabetes.APP_FEATURES})
    x["Age"] = random.integers(1, 14, 3000)
    x["BMI"] = random.integers(18, 50, 3000)
    y = pd.Series((x["BMI"] + random.normal(0, 8, 3000) > 40).astype(int))
    model = diabetes.logistic_regression(list(x)).fit(x, y)
    return common.make_bundle("diabetes_risk_v1", model, x, y), x


def test_explanations_add_up_to_the_prediction(bundle):
    bundle, x = bundle
    found = predictions.predict(bundle, x)      # raises if they do not
    assert found["risk"].between(0, 1).all()
    assert (found["top"] == "BMI").mean() > 0.5


def test_risk_levels():
    levels = common.risk_level(np.array([0.09, 0.10, 0.19, 0.20]), 0.10)
    assert list(levels) == ["Low", "Medium", "Medium", "High"]


def test_threshold_reaches_the_wanted_recall():
    y = pd.Series([1] * 8 + [0] * 8)
    risk = np.linspace(0.8, 0.1, 16)
    threshold = common.choose_threshold(y, risk)
    assert (risk[:8] >= threshold).mean() >= common.TARGET_RECALL


def test_changed_data_file_is_refused(tmp_path):
    file = tmp_path / "data.csv"
    file.write_text("changed")
    with pytest.raises(SystemExit):
        common.check_file(file, diabetes.DATA_SHA256)


def test_age_is_counted_in_completed_years():
    born = pd.Series(pd.to_datetime(["2008-12-24", "2008-12-25"]))
    ages = predictions.years_between(born, date(2026, 12, 24))
    assert list(ages) == [18, 17]


def test_diabetes_inputs_never_guess():
    usual = {"born": pd.Timestamp("1960-01-01"), "gender": "Female",
             "Sex": 0, "BMI": 27.5, "smoking": "Former", "HighBP": 1,
             "Stroke": 0, "HeartDiseaseorAttack": 0, "Diabetes": 0}
    patients = pd.DataFrame([
        usual,
        usual | {"born": pd.Timestamp("2015-01-01")},   # a child
        usual | {"Diabetes": 1},                        # already known
        usual | {"BMI": None}, usual | {"BMI": 9.7},    # unusable BMI
        usual | {"smoking": None}, usual | {"Sex": None},
    ])
    x, skipped = predictions.diabetes_inputs(
        patients, date(2026, 12, 24), DETAILS)
    assert list(x.index) == [0] and sum(skipped.values()) == 6
    assert x.loc[0, "Smoker"] == 1 and x.loc[0, "Age"] == 10  # 65-69


@pytest.mark.parametrize("code, words", [
    (1, "18-24"), (2, "25-29"), (9, "60-64"), (13, "80 or older")])
def test_survey_age_groups(code, words):
    assert predictions.survey_age(code) == words


def test_missing_values_are_counted_as_skipped():
    skipped = Counter()
    frame = pd.DataFrame({"a": [1, None]})
    kept = predictions.keep(
        frame, [("no a", lambda f: f["a"] > 0)], skipped)
    assert len(kept) == 1 and skipped == {"no a": 1}


@pytest.mark.parametrize("code, group", [
    ("250.83", "diabetes"), ("428", "circulatory"), ("786", "respiratory"),
    ("V57", "other"), ("?", "other"), ("820", "injury")])
def test_diagnosis_groups(code, group):
    assert readmission.diagnosis_group(code) == group


def test_no_patient_is_in_two_groups():
    data = pd.DataFrame({"patient": np.repeat(range(300), 3)})
    parts = [set(data.loc[rows, "patient"])
             for rows in readmission.split(data)]
    assert set.union(*parts) == set(range(300))
    assert not (parts[0] & parts[1] or parts[0] & parts[2]
                or parts[1] & parts[2])
