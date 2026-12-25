"""
Split the first multi-disease model file into one file per disease.

Run once from the project root (under 1 minute):
    .venv\\Scripts\\python.exe -m backend.ml.split_disease_models

The first version of multi_disease_risk_v1 was one file holding seven
separate models. This copies each model, unchanged, into
models/trained/multi_disease_risk_v1/. Nothing is retrained, and the first
file is kept. Afterwards every new file is compared with the first file on
all people in the survey, and must give exactly the same results.

New installations do not need this: training saves separate files.
"""

import sys

from . import common  # first, because it limits the number of threads

import numpy as np

from .train_multi_disease_risk import (
    DISEASES, NAME, load_data, load_models, model_name,
)


def main() -> int:
    for disease in DISEASES:
        common.stop_if_saved(model_name(disease))
    first, details = common.load(NAME)
    shared = {k: v for k, v in details.items()
              if k not in ("name", "results", "model_sha256")}
    for disease, bundle in first["diseases"].items():
        common.save(model_name(disease), bundle,
                    {**shared, "results": details["results"][disease]})

    print("\nComparing the new files with the first file...", flush=True)
    people, _ = load_data()
    copies, copied = load_models()
    for disease, bundle in first["diseases"].items():
        copy = copies["diseases"][disease]
        x = people[bundle["features"]]
        same = (
            np.array_equal(bundle["model"].predict_proba(x),
                           copy["model"].predict_proba(x))
            and common.explain(bundle, x).equals(common.explain(copy, x))
            and copy["cutoffs"] == bundle["cutoffs"]
            and copied["results"][disease] == details["results"][disease])
        if not same:
            print(f"STOPPED: {disease} differs. Do not use the new files.")
            return 1
        print(f"  {disease:15}{len(x):,} people: identical risks and "
              "reasons")
    print("\nSPLIT COMPLETE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
