"""Next steps from published guidelines that fit a patient's record.

These are fixed rules, not the output of a model. Each one repeats what its
source recommends for people like this patient, and a doctor decides on it.
The sources were checked in December 2026.
"""

from collections.abc import Callable
from dataclasses import dataclass


USPSTF = "https://www.uspreventiveservicestaskforce.org/uspstf/recommendation/"


@dataclass(frozen=True)
class Facts:
    """What the rules look at. levels holds the Medium and High estimates
    that no doctor has rejected."""

    age: int
    bmi: float | None
    smokes: bool
    recorded: frozenset[str]
    levels: dict[str, str]


@dataclass(frozen=True)
class Rule:
    key: str
    # The estimate it belongs to; None if it follows from the record alone.
    risk: str | None
    # One of the types in clinical_decision_recommendations.
    kind: str
    action: str
    # Why it applies to this patient.
    reason: str
    source: str
    url: str
    applies: Callable[[Facts], bool] = lambda facts: True


RULES = (
    Rule("blood-pressure", "hypertension", "Investigation",
         "Measure the blood pressure at the clinic. If it is high, confirm "
         "it with readings outside the clinic before starting treatment.",
         "Raised estimate for high blood pressure, which is not a confirmed diagnosis.",
         "USPSTF 2021, Grade A: hypertension screening in adults",
         USPSTF + "hypertension-in-adults-screening"),
    Rule("blood-sugar", "diabetes", "Investigation",
         "Test the fasting blood sugar or HbA1c, or do an oral glucose "
         "tolerance test.",
         "Raised estimate for diabetes, aged 35 to 70 with a BMI of 25 or "
         "more.",
         "USPSTF 2021, Grade B: prediabetes and type 2 diabetes screening",
         USPSTF + "screening-for-prediabetes-and-type-2-diabetes",
         lambda f: 35 <= f.age <= 70 and (f.bmi or 0) >= 25),
    Rule("statin", "heart_disease", "Preventive Care",
         "Work out the 10-year cardiovascular risk. If it is 10% or more, "
         "discuss starting a statin.",
         "Raised estimate for heart disease, aged 40 to 75 with diabetes, "
         "high blood pressure or smoking, and no recorded stroke.",
         "USPSTF 2022, Grade B: statins for primary prevention",
         USPSTF + "statin-use-in-adults-preventive-medication",
         lambda f: 40 <= f.age <= 75 and "stroke" not in f.recorded and (
             f.smokes or bool(f.recorded & {"diabetes", "hypertension"}))),
    Rule("stroke-factors", "stroke", "Preventive Care",
         "Check the risk factors that can be treated: blood pressure, "
         "cholesterol, blood sugar, weight and tobacco use.",
         "Raised estimate for stroke, which is not a confirmed diagnosis.",
         "AHA/ASA 2024: primary prevention of stroke",
         "https://www.ahajournals.org/doi/10.1161/STR.0000000000000475"),
    Rule("copd-spirometry", "copd", "Investigation",
         "Ask about breathlessness, long-lasting cough and phlegm. If "
         "present, do spirometry: a ratio of FEV1 to FVC below 0.7 after a "
         "bronchodilator is needed to diagnose COPD.",
         "Raised estimate for COPD, which is not a confirmed diagnosis.",
         "GOLD 2027 report: diagnosis of COPD",
         "https://goldcopd.org/wp-content/uploads/2026/11/"
         "GOLD-Report-2027-FINAL-v1.0-15Nov2026_Reduced_WMV.pdf"),
    Rule("asthma-spirometry", "asthma", "Investigation",
         "Ask about wheezing, breathlessness, chest tightness and cough. If "
         "present, do spirometry before and after a bronchodilator, if "
         "possible before starting treatment.",
         "Raised estimate for asthma, which is not a confirmed diagnosis.",
         "GINA 2025 report: diagnosis of asthma",
         "https://ginasthma.org/wp-content/uploads/2025/11/"
         "GINA-2025-Update-25_11_08-WMS.pdf"),
    Rule("kidney-tests", "kidney_disease", "Investigation",
         "Test both the eGFR in the blood and the albumin in the urine.",
         "Raised estimate for chronic kidney disease, which is not a "
         "confirmed diagnosis.",
         "KDIGO 2024: evaluation of chronic kidney disease",
         "https://kdigo.org/wp-content/uploads/2024/03/"
         "KDIGO-2024-CKD-Guideline.pdf"),
    Rule("discharge", "readmission", "Monitoring",
         "Make sure that a follow-up visit is booked and the medicine list "
         "is checked. After a discharge, phone the patient within 3 days.",
         "Raised estimate for readmission within 30 days.",
         "AHRQ: Re-Engineered Discharge (RED) Toolkit",
         "https://www.ahrq.gov/patient-safety/settings/hospital/red/"
         "toolkit/index.html"),
    Rule("tobacco", None, "Lifestyle",
         "Advise the patient to stop smoking. Offer counselling and "
         "approved medicines that help.",
         "Recorded as a current smoker.",
         "USPSTF 2021, Grade A: tobacco smoking cessation in adults",
         USPSTF
         + "tobacco-use-in-adults-and-pregnant-women-counseling-and-"
         "interventions",
         lambda f: f.smokes),
    Rule("weight", None, "Lifestyle",
         "Offer or refer to an intensive programme for diet and physical "
         "activity.",
         "Recorded BMI of 30 or more.",
         "USPSTF 2018, Grade B: behavioural weight loss in adults",
         USPSTF + "obesity-in-adults-interventions",
         lambda f: (f.bmi or 0) >= 30),
)


def fitting(facts: Facts) -> list[Rule]:
    """The rules for this patient. All of them are about adults."""
    if facts.age < 18:
        return []
    return [rule for rule in RULES
            if (rule.risk is None or rule.risk in facts.levels)
            and rule.applies(facts)]
