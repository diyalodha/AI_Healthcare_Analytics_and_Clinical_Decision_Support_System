"""Machine learning tests. They need no database and no downloaded data;
the numbers below are made up only to test the code."""

from collections import Counter
from datetime import date

import numpy as np
import pandas as pd
import pytest

from backend.ml import cdc_survey, common, predict_patients as predictions
from backend.ml import train_multi_disease_risk as multi
from backend.ml import train_readmission_risk as readmission


DETAILS = {"input_range": {"BMI": [12, 99], "DaysInHospital": [1, 14]}}


@pytest.fixture(scope="module")
def bundle():
    """A small model with a known pattern: risk rises with BMI."""
    random = np.random.default_rng(1)
    x = pd.DataFrame({f: random.integers(0, 2, 3000)
                      for f in multi.inputs_for("Diabetes")})
    x["Age"] = random.integers(1, 14, 3000)
    x["BMI"] = random.uniform(18, 50, 3000)
    x["Smoking"] = random.choice(["Never", "Former", "Current"], 3000)
    y = pd.Series((x["BMI"] + random.normal(0, 8, 3000) > 40).astype(int))
    model = multi.logistic_regression(list(x)).fit(x, y)
    return common.make_bundle("Diabetes", model, x, y), x


def test_explanations_add_up_to_the_prediction(bundle):
    bundle, x = bundle
    found = predictions.predict(bundle, x)      # raises if they do not
    assert found["risk"].between(0, 1).all()
    assert (found["top"] == "BMI").mean() > 0.5


def test_reasons_can_be_left_out_for_low_risk(bundle):
    bundle, x = bundle
    found = predictions.predict(bundle, x, explain_low=False)
    assert (found["raises"].isna() == (found["level"] == "Low")).all()


def test_recorded_diseases_are_not_predicted(bundle):
    bundle, x = bundle
    x = x.assign(Diabetes=[1, 0] * 1500)
    found = predictions.predict_diseases({"diseases": {"Diabetes": bundle}}, x)
    assert list(found["Diabetes"].index) == list(x.index[1::2])


@pytest.fixture
def saved_models(bundle, tmp_path, monkeypatch):
    """Seven saved test models in a temporary folder."""
    monkeypatch.setattr(common, "MODEL_DIR", tmp_path)
    for disease in multi.DISEASES:
        common.save(multi.model_name(disease), bundle[0], {
            "target": "t", "data": {"sha256": "a"},
            "input_range": DETAILS["input_range"], "results": disease})
    return tmp_path


def test_each_disease_has_its_own_file(saved_models):
    models, details = multi.load_models()
    assert list(models["diseases"]) == list(multi.DISEASES)
    assert details["results"] == {d: d for d in multi.DISEASES}
    assert len(list(saved_models.rglob("*.joblib"))) == 7


def test_a_changed_or_missing_model_file_is_refused(saved_models):
    stroke = (saved_models / multi.model_name("Stroke")).with_suffix(
        ".joblib")
    stroke.write_bytes(stroke.read_bytes() + b"x")
    with pytest.raises(SystemExit):
        multi.load_models()
    stroke.unlink()
    with pytest.raises(SystemExit):
        multi.load_models()


def test_models_from_different_data_are_not_mixed(saved_models, bundle):
    common.save(multi.model_name("Stroke"), bundle[0], {
        "target": "t", "data": {"sha256": "b"},
        "input_range": DETAILS["input_range"], "results": "Stroke"})
    with pytest.raises(SystemExit):
        multi.load_models()


@pytest.mark.parametrize("disease", multi.DISEASES)
def test_a_disease_is_never_its_own_input(disease):
    inputs = multi.inputs_for(disease)
    assert disease not in inputs and len(inputs) == 10


def test_risk_levels():
    risk = np.array([0.09, 0.10, 0.19, 0.20])
    assert list(common.risk_level(risk, {"average_risk": 0.10})) == [
        "Low", "Medium", "Medium", "High"]
    own = {"average_risk": 0.10, "cutoffs": (0.15, 0.195)}
    assert list(common.risk_level(risk, own)) == [
        "Low", "Low", "Medium", "High"]


def test_threshold_reaches_the_wanted_recall():
    y = pd.Series([1] * 8 + [0] * 8)
    risk = np.linspace(0.8, 0.1, 16)
    threshold = common.choose_threshold(y, risk)
    assert (risk[:8] >= threshold).mean() >= common.TARGET_RECALL


def test_changed_data_file_is_refused(tmp_path):
    file = tmp_path / "data.csv"
    file.write_text("changed")
    with pytest.raises(SystemExit):
        common.check_file(file, cdc_survey.DATA_SHA256)


def test_age_is_counted_in_completed_years():
    born = pd.Series(pd.to_datetime(["2008-12-24", "2008-12-25"]))
    ages = predictions.years_between(born, date(2026, 12, 24))
    assert list(ages) == [18, 17]


def test_sas_numbers():
    raw = np.array([
        [0x41, 0x10, 0, 0, 0, 0, 0, 0],      # 1
        [0xC2, 0x64, 0x80, 0, 0, 0, 0, 0],   # -100.5
        [0, 0, 0, 0, 0, 0, 0, 0],            # 0
        [0x2E, 0, 0, 0, 0, 0, 0, 0],         # missing
    ], np.uint8)
    values = cdc_survey.to_numbers(raw)
    assert list(values[:3]) == [1, -100.5, 0] and np.isnan(values[3])


def test_disease_inputs_never_guess():
    usual = {"born": pd.Timestamp("1960-01-01"), "gender": "Female",
             "Sex": 0, "BMI": 27.5, "smoking": "Former",
             **dict.fromkeys(multi.DISEASES, 0)}
    patients = pd.DataFrame([
        usual,
        usual | {"born": pd.Timestamp("2015-01-01")},   # a child
        usual | {"BMI": None}, usual | {"BMI": 9.7},    # unusable BMI
        usual | {"smoking": None}, usual | {"Sex": None},
        usual | dict.fromkeys(multi.DISEASES, 1),       # nothing to predict
    ])
    x, skipped = predictions.disease_inputs(
        patients, date(2026, 12, 24), DETAILS)
    assert list(x.index) == [0] and sum(skipped.values()) == 6
    assert x.loc[0, "Smoking"] == "Former" and x.loc[0, "Age"] == 10  # 65-69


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
