"""
Count the real people behind the estimates, for the website.

Run from the project root (about 30 seconds):
    .venv\\Scripts\\python.exe -m backend.ml.compare_people

It reads the original public data and the trained models, changes neither,
and writes models/trained/people.json with counts only:

- For each range of estimates, how many people of the test data had such an
  estimate and how many of them really had the disease. This is what the
  picture of 100 people shows.
- How many people of the training data share a patient's age group, sex,
  smoking and BMI class, and how many share the age band and the other
  diseases. This is how the website notices that a patient is unusual.
- Whether the estimates were worse for unusual people in the test data.

Run it again after training new models; the website ignores counts that
belong to other models.
"""

import json
import sys

from . import common  # first, because it limits the number of threads

import numpy as np
import pandas as pd

from . import train_multi_disease_risk as survey
from . import train_readmission_risk as hospital
from ..app import people


EDGES = [0, 1, 2, 3, 5, 7.5, 10, 15, 20, 30, 40, 50, 60, 70, 80, 90]
# A share of fewer people than this would mostly be chance.
FEWEST = 100


def bands(risk: np.ndarray, real: np.ndarray) -> list[dict]:
    """Ranges of estimates with enough people in each, lowest first."""
    percent, found, end = 100 * risk, [], None
    for start in reversed(EDGES):
        inside = percent >= start
        if end is not None:
            inside &= percent < end
        if inside.sum() >= FEWEST:
            found.insert(0, {
                "from_percent": start, "to_percent": end,
                "people": int(inside.sum()), "had_it": int(real[inside].sum())})
            end = start
    # Too few people below the lowest range: they join it.
    lowest = found[0]
    if lowest["from_percent"]:
        inside = percent < (lowest["to_percent"] or np.inf)
        lowest.update(from_percent=0, people=int(inside.sum()),
                      had_it=int(real[inside].sum()))
    return found


def main() -> int:
    print("Reading the survey...", flush=True)
    data, _ = survey.load_data()
    train, _, test = survey.split(data)
    bundle, _ = survey.load_models()
    names = list(survey.DISEASES)

    def recorded(rows):
        return sum(rows[d].astype(int) * 2 ** i
                   for i, d in enumerate(names)).to_numpy()

    def persons(rows):
        return pd.Series([people.person_key(*row) for row in zip(
            rows["Age"], rows["Sex"], rows["BMI"], rows["Smoking"])])

    learned, tested = data.loc[train], data.loc[test]
    same_person = persons(learned).value_counts()
    by_diseases = np.zeros((3, 2 ** len(names)), int)
    np.add.at(by_diseases, (np.digitize(learned["Age"], people.AGE_BANDS),
                            recorded(learned)), 1)

    estimates, checks = {}, []
    person = persons(tested).map(same_person).fillna(0).to_numpy()
    band = np.digitize(tested["Age"], people.AGE_BANDS)
    for i, disease in enumerate(names):
        part = bundle["diseases"][disease]
        risk = part["model"].predict_proba(tested[part["features"]])[:, 1]
        real = tested[disease].to_numpy()
        estimates[survey.FILES[disease]] = bands(risk, real)
        others = recorded(tested) & ~(2 ** i)
        similar = by_diseases[band, others] + by_diseases[band, others | 2**i]
        checks.append(pd.DataFrame({
            "few": np.minimum(similar, person) < people.FEW,
            "risk": risk, "real": real}))
    checks = pd.concat(checks)

    bundle, _ = common.load(hospital.NAME)
    stays = hospital.load_data()
    left = stays.loc[hospital.split(stays)[2]]
    estimates["readmission"] = bands(
        bundle["model"].predict_proba(left[bundle["features"]])[:, 1],
        left["readmitted"].to_numpy())

    result = {
        "models": {name: json.loads(
            (common.MODEL_DIR / f"{name}.json").read_text("utf-8")
        )["model_sha256"] for name in (
            *map(survey.model_name, names), hospital.NAME)},
        "learned_from": len(learned),
        "estimates": estimates,
        "tested": {
            "few" if few else "enough": {
                "estimates": len(rows), "expected": round(rows["risk"].sum()),
                "real": int(rows["real"].sum())}
            for few, rows in checks.groupby("few")},
        "persons": {k: int(n) for k, n in sorted(same_person.items())},
        "diseases_by_age_band": by_diseases.tolist(),
    }
    people.FILE.write_text(json.dumps(result) + "\n", encoding="utf-8")
    print(f"Saved {people.FILE.relative_to(common.PROJECT_ROOT)}")
    for name, rows in estimates.items():
        print(f"{name:15}" + "  ".join(
            f"{r['from_percent']}%+: {100 * r['had_it'] / r['people']:.0f}"
            for r in rows))
    for name, row in result["tested"].items():
        print(f"{name} similar people: {row['estimates']:,} estimates, "
              f"{row['expected']:,} cases expected, {row['real']:,} real")
    return 0


if __name__ == "__main__":
    sys.exit(main())
