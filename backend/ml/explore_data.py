"""
Explore the real public data behind the models (EDA).

Run from the project root (about 30 seconds):
    .venv\\Scripts\\python.exe -m backend.ml.explore_data

It reads the original survey and hospital data, changes nothing, and writes
models/trained/exploration.json with counts only, for the website and the
documentation. The shares describe the people who took part. They are not
weighted to represent the whole population.
"""

import json
import sys

from . import common  # first, because it limits the number of threads

import numpy as np
import pandas as pd

from . import cdc_survey
from . import train_multi_disease_risk as survey
from . import train_readmission_risk as hospital
from ..app import people


FILE = common.MODEL_DIR / "exploration.json"
AGES = ["18-24", *(f"{a}-{a + 4}" for a in range(25, 80, 5)), "80+"]


def shares(groups: pd.Series, order: list, real: pd.DataFrame) -> list[dict]:
    """How many people of each group have each disease."""
    return [{"group": str(name), "people": int((groups == name).sum()),
             "cases": {column: int(real.loc[groups == name, column].sum())
                       for column in real}} for name in order]


def main() -> int:
    print("Reading the survey...", flush=True)
    raw = cdc_survey.read_columns(
        ["_AGEG5YR", "_SEX", "_BMI5", "_SMOKER3",
         *(question for question, _, _ in survey.DISEASES.values())])
    known = {"Age": raw["_AGEG5YR"] <= 13, "BMI": raw["_BMI5"].notna(),
             "Smoking": raw["_SMOKER3"] <= 4}
    known |= {survey.FILES[name]: raw[question].isin(yes + no)
              for name, (question, yes, no) in survey.DISEASES.items()}
    missing = {name: int((~found).sum()) for name, found in known.items()}
    took_part = len(raw)
    del raw, known

    data, _ = survey.load_data()
    real = data[list(survey.DISEASES)].rename(columns=survey.FILES)
    names = list(real)
    count = real.sum(axis=1)
    together = real.T.astype(int).dot(real.astype(int))
    result = {"survey": {
        "name": "CDC BRFSS 2023", "took_part": took_part, "used": len(data),
        "missing": missing,
        "cases": {name: int(real[name].sum()) for name in names},
        "by_age": shares(data["Age"].map(lambda a: AGES[a - 1]), AGES, real),
        "by_sex": shares(data["Sex"].map({0: "Female", 1: "Male"}),
                         ["Female", "Male"], real),
        "by_smoking": shares(data["Smoking"], ["Never", "Former", "Current"],
                             real),
        "by_bmi": shares(pd.Series(np.digitize(
            data["BMI"], people.BMI_CLASSES)).map(dict(enumerate(
                people.BMI_WORDS))), people.BMI_WORDS, real),
        "number_of_diseases": [int((count == n).sum()) for n in range(8)],
        # Of the people with the first disease, how many have the second.
        "together": {a: {b: int(together.loc[a, b]) for b in names if b != a}
                     for a in names},
    }}
    del data, real

    stays = hospital.load_data()
    back = stays[["readmitted"]]

    def stay_shares(column, order, names=None):
        rows = shares(stays[column], order, back)
        return [{"group": names[i] if names else r["group"],
                 "stays": r["people"], "readmitted": r["cases"]["readmitted"]}
                for i, r in enumerate(rows)]
    result["hospital"] = {
        "name": "Diabetes 130-US Hospitals 1999-2008", "stays": len(stays),
        "readmitted": int(stays["readmitted"].sum()),
        "by_prior_stays": stay_shares(
            "PriorInpatient", range(6), ["0", "1", "2", "3", "4", "5 or more"]),
        "by_age": stay_shares("Age", range(0, 100, 10), [
            f"{a}-{a + 9}" for a in range(0, 100, 10)]),
        "by_days": stay_shares("DaysInHospital", range(1, 15)),
    }
    FILE.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(f"Saved {FILE.relative_to(common.PROJECT_ROOT)}\n")
    print(f"{'Age':8}" + "".join(f"{n[:12]:>14}" for n in names))
    for row in result["survey"]["by_age"]:
        print(f"{row['group']:8}" + "".join(
            f"{row['cases'][n] / row['people']:14.1%}" for n in names))
    return 0


if __name__ == "__main__":
    sys.exit(main())
