# AI Model Documentation

The project's aim is to help doctors notice patients at risk early and see why. Seven disease models and one readmission model do this, trained on real public medical data. They support a doctor's decision and do not make a diagnosis.

**For academic use only. The models have not been clinically validated.**

## The models

| | Disease risk (`multi_disease_risk_v1`) | Readmission risk (`readmission_risk_v1`) |
|---|---|---|
| Question | Which of seven diseases may this person already have? | Will this patient with diabetes be readmitted within 30 days? |
| Data | [CDC BRFSS 2023 health survey](https://www.cdc.gov/brfss/annual_data/annual_2023.html), original file | [Diabetes 130-US Hospitals, 1999-2008](https://doi.org/10.24432/C5230J) |
| Real records used | 370,273 people | 99,340 hospital stays of 69,987 patients |
| Inputs | Age, sex, BMI, smoking and the other six diseases | Hospital stays in the year before, days in hospital, age, emergency admission, sex |
| Method | Seven separate logistic regressions, one per disease | Logistic regression |

An earlier model, `diabetes_risk_v1`, covered diabetes only. The seven disease models replace it.

### Files

Each disease has its own model file (`.joblib`) and results file (`.json`) in `models/trained/multi_disease_risk_v1/`, for example `stroke.joblib` and `stroke.json`. Together the seven are one version. The scores first saved in the database came from a single file holding the same seven models, `multi_disease_risk_v1.joblib`; `backend/ml/split_disease_models.py` copied them into separate files and confirmed identical results for all 370,273 people.

If a disease model is changed, give the set a new version instead of replacing v1, so that saved predictions can always be traced to the model that made them.

## Diseases covered

The database has 12 diseases. The survey has real answers for eight of them, in seven groups (type 1 and type 2 diabetes are one group). It has no question about **epilepsy, heart failure, pneumonia or tuberculosis**, so there is no model for these.

## Ground truth

- The models learn only from real records. No rows were invented, copied or rebalanced, and the project's synthetic patients were not used for training.
- The training scripts stop if a data file differs from the original download (SHA-256 check). The survey reader was checked against the CDC codebook: the answer counts of all 433,323 people match.
- 63,050 survey participants did not answer one of the questions used and were left out. Nothing was filled in.
- The readmission data has 101,766 stays. The 2,423 stays that ended in death or hospice care were left out, because readmission is impossible or not expected, and so were 3 stays with unknown gender.
- When patients are scored, missing or impossible values are never filled in. The patient is left out and counted instead.

## Results

Each model was tested on the 20% of people it had not seen. All hospital stays of one patient were kept together, so no patient was in both training and testing. AUC is 0.5 for guessing and 1.0 for a perfect model.

| | Really have it | **AUC** (95% range) | Recall | Precision |
|---|---|---|---|---|
| COPD | 7.6% | **0.838** (0.831 to 0.843) | 75.1% | 21.4% |
| Coronary heart disease | 8.6% | **0.828** (0.823 to 0.832) | 74.8% | 21.9% |
| Stroke | 4.3% | **0.795** (0.788 to 0.803) | 75.0% | 9.9% |
| Diabetes | 13.7% | **0.793** (0.788 to 0.797) | 74.5% | 27.9% |
| Chronic kidney disease | 4.8% | **0.789** (0.782 to 0.796) | 74.7% | 11.0% |
| Hypertension | 41.0% | **0.786** (0.783 to 0.789) | 74.7% | 62.0% |
| Asthma | 14.8% | **0.668** (0.662 to 0.673) | 74.4% | 19.6% |
| Readmission within 30 days | 11.2% | **0.634** (0.620 to 0.647) | 77.3% | 13.9% |

Recall is the share of real cases found, and precision is the share of flagged people who are real cases. Both use a threshold chosen on separate validation data to find about 75% of real cases. Accuracy is misleading here: always answering "no" would be 95.7% accurate for stroke but find nobody.

### Risk levels

For diseases, High means a higher estimated risk than 90% of the people in the training data, and Medium means higher than 60%. For readmission, Medium is the average risk or more, and High is at least twice the average. This is how many people at each level really had the disease or were readmitted, in the test data:

| | Low | Medium | High |
|---|---|---|---|
| COPD | 1.7% | 10.6% | 34.1% |
| Coronary heart disease | 2.0% | 13.3% | 33.8% |
| Stroke | 1.3% | 6.3% | 16.2% |
| Diabetes | 4.9% | 21.6% | 42.3% |
| Chronic kidney disease | 1.5% | 6.7% | 18.4% |
| Hypertension | 24.2% | 61.3% | 80.5% |
| Asthma | 9.9% | 17.4% | 36.9% |
| Readmission within 30 days | 8.6% | 15.6% | 28.4% |

### Choices

- **Only inputs a patient record can supply.** The survey also asks about income and general health, for example, but this project's records do not hold that.
- **A disease is never its own input.** The model for stroke, for example, uses the other six diseases but not stroke.
- **Separate models instead of one combined model.** A combined model that predicts all seven diseases at once cannot use a patient's other diseases as inputs. In a comparison on the validation data, one neural network for all seven scored 0.02 to 0.07 lower AUC than the separate models.
- **Logistic regression instead of a more complex method.** Gradient boosting and a neural network were at most 0.005 better (see below), and logistic regression can be explained exactly.
- **Extreme BMI.** All values above 45 are treated the same, so a few unlikely answers (up to 99) cannot distort the results. No rows were removed for this.

## Comparison of three methods

`backend/ml/compare_methods.py` trained gradient boosting and a neural network (ANN) for every risk, on the same people as the models in use. The networks have two hidden layers for hypertension (32 and 16 units) and three for the others (64, 32 and 16). The size was chosen on the validation data. This table shows the AUC on the test data:

| Risk | Logistic regression (in use) | Gradient boosting | Neural network (ANN) |
|---|---|---|---|
| COPD | 0.838 | 0.842 | 0.840 |
| Coronary heart disease | 0.828 | 0.830 | 0.828 |
| Stroke | 0.795 | 0.800 | 0.799 |
| Diabetes | 0.793 | 0.794 | 0.794 |
| Chronic kidney disease | 0.789 | 0.790 | 0.789 |
| Hypertension | 0.786 | 0.789 | 0.789 |
| Asthma | 0.668 | 0.672 | 0.669 |
| Readmission within 30 days | 0.634 | 0.634 | 0.627 |

The neural network was better by at most 0.004 (stroke) and worse by 0.007 for readmission. The F1 values are also nearly equal:

| Risk | F1: logistic regression | F1: gradient boosting | F1: neural network |
|---|---|---|---|
| COPD | 0.333 | 0.337 | 0.335 |
| Coronary heart disease | 0.339 | 0.341 | 0.341 |
| Stroke | 0.175 | 0.178 | 0.178 |
| Diabetes | 0.406 | 0.405 | 0.406 |
| Chronic kidney disease | 0.192 | 0.192 | 0.192 |
| Hypertension | 0.678 | 0.681 | 0.680 |
| Asthma | 0.310 | 0.311 | 0.309 |
| Readmission within 30 days | 0.236 | 0.235 | 0.232 |

A deeper method therefore brings almost nothing here: there are few inputs, and their effects mostly add up. The models in use were kept. The website shows the comparison under **Analytics → AI models**.

## Explanations

Predictions come with SHAP values: how much each input raised or lowered that patient's risk. For logistic regression they are calculated exactly, and the script checks that they add up to the prediction. Example wording:

> Estimated risk of COPD: 31.2%. The average in the training data is 7.6%. Raises the risk: current smoker; age 80 or older; BMI 45.7. Lowers the risk: no asthma recorded; no high blood pressure recorded; male; no coronary heart disease recorded.

Reasons are saved for Medium and High disease results and for readmission. For Low disease results, the API works them out on request.

The reasons describe how the model works. They do not prove a cause.

## Comparison with real people

`backend/ml/compare_people.py` counts people in the public data and saves the counts in `models/trained/people.json`. It changes neither the data nor the models. The website uses the counts in two places.

**Show as 100 people.** The test data is divided into ranges of estimates, each with at least 100 people. For an estimate of 28.2% for diabetes, for example, the range is 20% to 30%: 9,801 people were in it, and 2,484 of them (25 of 100) had diabetes. The picture therefore shows what really happened, not the estimate again.

**Does the model know patients like this?** The website counts how many of the 222,163 people in the training data

- have the same age group, sex, smoking status and BMI class, and
- have the same age band and the same other diseases.

If either number is below 30, the doctor is told that the patient is unusual for the model. The limit comes from the test data:

| Similar people in the training data | Estimates | Cases expected | Real cases |
|---|---|---|---|
| 30 or more | 514,340 | 69,357 | 69,223 |
| Fewer than 30 | 4,045 | 829 | 957 |

For unusual people, the real number of cases was about 15% higher than the models expected. The check does not cover readmission.

## Scoring the project's patients

`backend/ml/predict_patients.py` scores adults for each of the seven diseases that is not already recorded for them. For adults with recorded diabetes, it also scores readmission risk at the end of their latest finished hospital stay.

| Model input | Taken from |
|---|---|
| Diseases | Confirmed or resolved diagnoses: I10, I25, I63, E10 or E11, J44, J45 and N18. No diagnosis counts as "no". |
| Smoking | Never, former or current smoker |
| Earlier hospital stays | Stays that began in the 365 days before |
| Emergency admission | Admission type "Emergency" |

| Table | Contents |
|---|---|
| `prediction_sessions`, `patient_prediction_sessions_map` | One row per patient and model, listing every estimate |
| `disease_risk_predictions` | One row with reasons for each disease at Medium or High risk |
| `explainable_ai_results` | Readmission estimates with reasons |
| `ai_model_history`, `model_training_datasets`, `model_performance_log` | Model versions, training data and test results (scores are percentages) |

Saved rows have `Created_By = 'ML_MODEL'`. All other rows in `prediction_sessions` and `explainable_ai_results` are synthetic examples, not model output. Results of `diabetes_risk_v1` are kept with `Is_Active = 0`.

## Limitations

- **The patients are synthetic.** Their results demonstrate the system and are not medical findings.
- **Younger adults.** At the chosen thresholds, the models find only 9% to 30% of people aged 18 to 44 who have a disease (asthma: 91%). A low score does not rule a disease out.
- **Many false alarms.** Except for hypertension, most flagged people do not have the disease.
- **Asthma and readmission are hard to predict.** Use these scores to rank patients, not to decide about one patient.
- **Self-reported answers.** The survey asks what people were told by a health professional. It shows who has a disease, not who will develop it.
- **US data.** The results may not hold in other countries, and the hospital data is from 1999 to 2008.
- **Old hospital stays.** The 30 days after most scored stays have already passed, so those scores show what the system would have said at the time.

## Run it

Download the data into these folders (Git ignores them):

| File | Folder |
|---|---|
| [LLCP2023XPT.zip](https://www.cdc.gov/brfss/annual_data/2023/files/LLCP2023XPT.zip) (do not unpack) | `datasets/external/cdc_brfss_2023/` |
| `diabetic_data.csv` from [this zip](https://archive.ics.uci.edu/static/public/296/diabetes+130-us+hospitals+for+years+1999-2008.zip) | `datasets/external/uci_296_readmission/` |

Then, from the project root:

```powershell
.venv\Scripts\python.exe -m backend.ml.train_multi_disease_risk
.venv\Scripts\python.exe -m backend.ml.train_multi_disease_risk stroke    # or only one disease
.venv\Scripts\python.exe -m backend.ml.train_readmission_risk
.venv\Scripts\python.exe -m backend.ml.compare_people
.venv\Scripts\python.exe -m backend.ml.compare_methods    # several minutes
.venv\Scripts\python.exe -m backend.ml.explore_data
.venv\Scripts\python.exe -m backend.ml.predict_patients
.venv\Scripts\python.exe -m backend.ml.predict_patients --apply
```

Each training script takes about a minute and never replaces a saved model or its results; `Installation_Guide.md` explains how to train them again in a new copy of the project. Without `--apply`, the last script changes nothing. The full results are in the `.json` files in `models/trained/`; the small model files of the versions in use are in Git too. `Data_Exploration.md` shows what the public data looks like.

## Data credits

- Centers for Disease Control and Prevention (CDC). Behavioral Risk Factor Surveillance System Survey Data. Atlanta, Georgia: U.S. Department of Health and Human Services, Centers for Disease Control and Prevention, 2023.
- Clore, J., Cios, K., DeShazo, J., & Strack, B. (2014). Diabetes 130-US Hospitals for Years 1999-2008. UCI Machine Learning Repository. https://doi.org/10.24432/C5230J. Licence: CC BY 4.0.
- First version only: CDC Diabetes Health Indicators. UCI Machine Learning Repository. https://doi.org/10.24432/C53919.
