"""What the models' real training and test data say about an estimate.

Two questions are answered from models/trained/people.json, which
backend/ml/compare_people.py counts from the original survey and hospital
data: how many people with such an estimate really had the disease, and
how many people like this patient the disease models have learned from.
"""

import json
from bisect import bisect_right
from functools import lru_cache

from .config import PROJECT_ROOT


FOLDER = PROJECT_ROOT / "models/trained"
FILE = FOLDER / "people.json"
# WHO classes: underweight, healthy, overweight, obese, severely obese.
BMI_CLASSES = [18.5, 25, 30, 40]
BMI_WORDS = ["BMI below 18.5", "BMI 18.5 to 25", "BMI 25 to 30",
             "BMI 30 to 40", "BMI of 40 or more"]
# First survey age group of the second and third band: 45 and 65 years.
AGE_BANDS = [6, 10]
AGE_WORDS = ["18 to 44", "45 to 64", "65 or older"]
# With fewer similar people than this, the estimates were clearly less
# reliable in the test data (see compare_people.py).
FEW = 30


@lru_cache
def saved() -> dict | None:
    """The counts, or None if they do not belong to the models in use."""
    try:
        found = json.loads(FILE.read_text("utf-8"))
        for name, checksum in found["models"].items():
            details = json.loads((FOLDER / f"{name}.json").read_text("utf-8"))
            if details["model_sha256"] != checksum:
                return None
        return found
    except (OSError, KeyError, ValueError):
        return None


def with_such_an_estimate(risk: str, percent: float) -> dict | None:
    """Real people of the test data whose estimate was in the same range."""
    found = saved()
    if not found:
        return None
    return next(band for band in reversed(found["estimates"][risk])
                if percent >= band["from_percent"] or not band["from_percent"])


def person_key(age_group: int, sex: int, bmi: float, smoking: str) -> str:
    return f"{age_group}-{sex}-{bisect_right(BMI_CLASSES, bmi)}-{smoking}"


def age_band(age_group: int) -> int:
    return bisect_right(AGE_BANDS, age_group)


def like_this_patient(row, diseases: list[str]) -> dict | None:
    """How many people of the training data are like the patient.

    row: the inputs of the disease models. diseases: their names in the
    order used for the counts. For each disease that is not recorded, the
    people counted have the same other diseases; whether they have the
    disease itself must not play a part.
    """
    found = saved()
    if not found:
        return None
    recorded = sum(2 ** i for i, name in enumerate(diseases) if row[name])
    band = age_band(row["Age"])
    counts = found["diseases_by_age_band"][band]
    return {
        "learned_from": found["learned_from"],
        "same_person": found["persons"].get(person_key(
            row["Age"], row["Sex"], row["BMI"], row["Smoking"]), 0),
        "bmi": BMI_WORDS[bisect_right(BMI_CLASSES, row["BMI"])],
        "ages": AGE_WORDS[band],
        "same_diseases": {
            name: counts[recorded] + counts[recorded + 2 ** i]
            for i, name in enumerate(diseases) if not row[name]},
        "few": FEW, "tested": found["tested"],
    }
