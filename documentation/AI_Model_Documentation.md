# AI Model Documentation

The project's aim is to help doctors notice patients at risk early and see why. Two models do this, trained on real public medical data. They support a doctor's decision and do not make a diagnosis.

**For academic use only. The models have not been clinically validated.**

## The two models

| | Diabetes risk (`diabetes_risk_v1`) | Readmission risk (`readmission_risk_v1`) |
|---|---|---|
| Question | Does this person already have prediabetes or diabetes? | Will this patient with diabetes be readmitted within 30 days? |
| Data | [CDC Diabetes Health Indicators](https://doi.org/10.24432/C53919) | [Diabetes 130-US Hospitals, 1999-2008](https://doi.org/10.24432/C5230J) |
| Real records used | 253,680 people | 99,340 hospital stays of 69,987 patients |
| Actual rate | 13.9% | 11.4% |
| Inputs | High blood pressure, stroke, coronary heart disease, smoking, sex, age, BMI | Hospital stays in the year before, days in hospital, age, emergency admission, sex |
| Model | Logistic regression | Logistic regression |

## Ground truth

- The models learn only from real records. No rows were invented, copied or rebalanced, and the project's synthetic patients were not used for training.
- The training scripts stop if a data file differs from the original UCI download (SHA-256 check).
- The readmission data has 101,766 stays. The 2,423 stays that ended in death or hospice care were left out, because readmission is impossible or not expected, and so were 3 stays with unknown gender.
- When patients are scored, missing or impossible values are never filled in. The patient is left out and counted instead.

## Results

Each model was tested on the 20% of people it had not seen. All stays of one patient were kept together, so no patient was in both training and testing.

| Test result | Diabetes | Readmission |
|---|---|---|
| **AUC** (0.5 is guessing, 1.0 is perfect) | **0.784** (0.779 to 0.789) | **0.634** (0.620 to 0.647) |
| Recall: real cases found | 74.9% | 77.3% |
| Precision: flagged cases that are real | 27.7% | 13.9% |
| Specificity | 68.3% | 39.8% |
| Accuracy | 69.2% | 44.0% |
| Accuracy of always answering "no" | 86.1% | 88.8% |

The ranges are 95% confidence intervals. Recall, precision, specificity and accuracy use a threshold chosen on separate validation data to find about 75% of real cases. Accuracy is misleading here: always answering "no" scores higher but finds nobody.

### Risk levels

Low is below the average risk in the training data, Medium is the average or more, and High is at least twice the average. In the test data the levels matched what really happened:

| Level | Really had diabetes | Really readmitted |
|---|---|---|
| Low | 5.7% | 8.6% |
| Medium | 21.1% | 15.6% |
| High | 38.2% | 28.4% |

### Choices

- **Only inputs a patient record can supply.** With all the available inputs, the AUC would be 0.824 for diabetes and 0.661 for readmission, but this project's records do not hold that information.
- **Logistic regression instead of gradient boosting.** With the inputs used, cross-validation gave almost the same AUC (diabetes 0.790 and 0.791, readmission 0.634 and 0.635), and logistic regression can be explained exactly.
- **Very high BMI.** BMI above 45 is treated as one group, because a few unlikely answers (70 to 98) otherwise made a very high BMI look safer. No rows were removed.

## Explanations

Every prediction comes with SHAP values: how much each input raised or lowered that patient's risk. For logistic regression they are calculated exactly, and the script checks that they add up to the prediction. Example wording:

> Raises the risk: BMI 44.3; coronary heart disease recorded; age 80 or older. Lowers the risk: no high blood pressure recorded; never smoked.

The reasons describe how the model works. They do not prove a cause.

| Most important inputs | Share of the total effect |
|---|---|
| Diabetes: BMI, high blood pressure, age | 30%, 28%, 27% |
| Readmission: earlier hospital stays, days in hospital, age | 57%, 21%, 14% |

## Scoring the project's patients

`backend/ml/predict_patients.py` scores adults without recorded diabetes for diabetes risk. For adults with recorded diabetes, it scores readmission risk at the end of their latest finished hospital stay.

| Model input | Taken from |
|---|---|
| High blood pressure, stroke, coronary heart disease | Confirmed or resolved diagnoses I10, I63 and I25. No diagnosis counts as "no". |
| Smoking | Current or former smoker, as in the survey ("at least 100 cigarettes ever") |
| Earlier hospital stays | Stays that began in the 365 days before |
| Emergency admission | Admission type "Emergency" |

Saved rows have `Created_By = 'ML_MODEL'`. All other rows in `prediction_sessions` and `explainable_ai_results` are synthetic examples, not model output. Model versions, training data and test results are in `ai_model_history`, `model_training_datasets` and `model_performance_log`, where scores are percentages.

## Limitations

- **The patients are synthetic.** Their results demonstrate the system and are not medical findings.
- **Diabetes only.** The models do not cover the other diseases in the database.
- **Readmission is hard to predict.** An AUC of 0.634 is modest. Use it to rank patients, not to decide about one patient.
- **Younger adults.** At the chosen threshold, the diabetes model finds only 31% of people aged 18 to 44 who have diabetes. A low score does not rule it out.
- **Many false alarms.** About 7 in 10 people flagged for diabetes do not have it.
- **US data.** The results may not hold in other countries, and the hospital data is from 1999 to 2008.
- **Self-reported answers.** The CDC data comes from a survey, not medical tests.
- **Old hospital stays.** The 30 days after most scored stays have already passed, so those scores show what the system would have said at the time.

## Run it

Download the data into these folders (Git ignores them):

| File | Folder |
|---|---|
| [data.csv](https://archive.ics.uci.edu/static/public/891/data.csv) | `datasets/external/uci_891_diabetes/` |
| `diabetic_data.csv` from [this zip](https://archive.ics.uci.edu/static/public/296/diabetes+130-us+hospitals+for+years+1999-2008.zip) | `datasets/external/uci_296_readmission/` |

Then, from the project root:

```powershell
.venv\Scripts\python.exe -m backend.ml.train_diabetes_risk
.venv\Scripts\python.exe -m backend.ml.train_readmission_risk
.venv\Scripts\python.exe -m backend.ml.predict_patients
.venv\Scripts\python.exe -m backend.ml.predict_patients --apply
```

Each training script takes about a minute and never replaces a saved model. Without `--apply`, the last script changes nothing. The full results are in `models/trained/*.json`; Git ignores the model files, which training recreates.

## Data credits

- CDC Diabetes Health Indicators. UCI Machine Learning Repository. https://doi.org/10.24432/C53919. Based on the CDC's Behavioral Risk Factor Surveillance System.
- Clore, J., Cios, K., DeShazo, J., & Strack, B. (2014). Diabetes 130-US Hospitals for Years 1999-2008. UCI Machine Learning Repository. https://doi.org/10.24432/C5230J. Licence: CC BY 4.0.
