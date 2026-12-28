"""The counts of real people that belong to the trained models."""

import pytest

from backend.app import people


DISEASES = ["Hypertension", "HeartDisease", "Stroke", "Diabetes", "COPD",
            "Asthma", "KidneyDisease"]


def test_the_counts_belong_to_the_models_in_use():
    assert people.saved(), "run backend.ml.compare_people"


@pytest.mark.parametrize("risk", [
    "hypertension", "heart_disease", "stroke", "diabetes", "copd", "asthma",
    "kidney_disease", "readmission"])
def test_every_estimate_has_a_range(risk):
    ranges = people.saved()["estimates"][risk]
    assert ranges[0]["from_percent"] == 0
    assert ranges[-1]["to_percent"] is None
    for lower, upper in zip(ranges, ranges[1:]):
        assert lower["to_percent"] == upper["from_percent"]
    assert all(r["people"] >= 100 and 0 <= r["had_it"] <= r["people"]
               for r in ranges)
    for percent in (0, 0.4, 20, 100):
        found = people.with_such_an_estimate(risk, percent)
        assert found["from_percent"] <= percent
        assert found["to_percent"] is None or percent < found["to_percent"]


def test_people_like_a_patient():
    found = people.saved()
    assert sum(found["persons"].values()) == found["learned_from"]
    assert sum(map(sum, found["diseases_by_age_band"])) == (
        found["learned_from"])
    healthy = {"Age": 5, "Sex": 0, "BMI": 24.9, "Smoking": "Never",
               **dict.fromkeys(DISEASES, 0)}
    usual = people.like_this_patient(healthy, DISEASES)
    assert usual["same_person"] > 1000 and usual["ages"] == "18 to 44"
    assert usual["bmi"] == "BMI 18.5 to 25"
    assert set(usual["same_diseases"]) == set(DISEASES)
    ill = people.like_this_patient(
        {**healthy, **dict.fromkeys(DISEASES[1:], 1)}, DISEASES)
    assert ill["same_diseases"].keys() == {"Hypertension"}
    assert ill["same_diseases"]["Hypertension"] < people.FEW


def test_counts_of_other_models_are_not_used(monkeypatch, tmp_path):
    changed = people.FILE.read_text("utf-8").replace(
        next(iter(people.saved()["models"].values())), "0" * 64)
    other = tmp_path / "people.json"
    other.write_text(changed, encoding="utf-8")
    monkeypatch.setattr(people, "FILE", other)
    people.saved.cache_clear()
    try:
        assert people.saved() is None
        assert people.with_such_an_estimate("stroke", 5) is None
    finally:
        people.saved.cache_clear()
