# System Architecture

How the parts of the system work together. For details, see `Data_Dictionary.md`, `AI_Model_Documentation.md` and `API_Documentation.md`.

![System architecture](Images/system_architecture.png)

## Parts

| Part | Technology | Job |
|---|---|---|
| Website | React 19, React Router, Vite | Shows each role its own pages. It never reads the database directly |
| API | Python 3.11, FastAPI, Uvicorn | Checks every request, reads and saves data, runs the models |
| Models | scikit-learn, SHAP values | Eight logistic regression models: seven diseases and readmission within 30 days |
| Database | MySQL 8.0 | 70 tables with 210 foreign keys and 6 views |
| Data scripts | Python, pandas | Create the synthetic data, load it, and check it against its source files |
| Model scripts | Python, scikit-learn | Train and test the models on public data, and score the patients |

The website, the API and the database run on one computer. `docker-compose.yml` starts a separate demo with made-up patients in two containers: one for MySQL, one for the API and the website. The API also serves the finished website, so users need only one address: http://127.0.0.1:8000.

## Two kinds of data

The system keeps two kinds of data strictly apart:

- **Real public data** trains and tests the models: the CDC health survey BRFSS 2023 and the Diabetes 130-US Hospitals data. It is stored in files, never in the database.
- **Synthetic patient data** fills the database, so that the website can be shown without any real patient. It is never used for training.

## Code

| Folder | Contents |
|---|---|
| `frontend/src/` | The website: `pages/` has one file per page, `charts.jsx` the charts, `api.js` the calls to the API |
| `backend/app/` | The API: `routers/` has one file per subject, `dependencies.py` the access rules, `guidelines.py` the guideline steps, `people.py` the comparison with real people |
| `backend/ml/` | Training, testing and scoring |
| `backend/etl/` | Loading and checking the data |
| `backend/dataset_generator/` | Creating the synthetic data |
| `backend/tests/` | Tests of the API, database, website and many users at once |
| `models/trained/` | The trained models and their test results |
| `database/` | SQL scripts. `schema/Current_Schema.sql` is the exact current structure |

## What happens when a doctor opens a patient

1. The browser asks the API for the patient. The login is sent along as a cookie that scripts cannot read.
2. The API checks the login, the role, and whether this doctor has treated this patient. If not, it answers "not found".
3. The API reads the record and the saved estimates from MySQL and writes the access to the audit log.
4. For each estimate, it adds the reasons and what happened to real people with a similar estimate.
5. The website shows the estimates. The doctor approves, changes or rejects each Medium or High result.
6. Only then can the patient see the result, together with a notification.

## Access

| Role | Can see | Can change |
|---|---|---|
| Doctor | Own patients | Reviews, guideline steps, diagnoses, prescriptions, notes, visits, follow-ups |
| Nurse | All patients | Nothing in the record |
| Patient | Own record, and results a doctor has reviewed | Own visits, refill requests |
| Admin | Accounts, audit log, names of patients; no medical details | Accounts, doctors' departments and status, visits |
| Data Analyst | Totals and model results only | Nothing |

## Security

- Passwords are stored as Argon2id hashes, and an account locks for 15 minutes after five wrong passwords.
- A login lasts 30 minutes and ends at logout, password change or deactivation.
- The API uses its own MySQL account, which can change only the columns it needs and cannot delete anything.
- The database password and the login secret are in `.env`, which is not in Git.
- A model is loaded only if its file matches the checksum saved after training.

`Testing_Report.md` lists how each of these was tested.

## Design decisions

| Decision | Reason |
|---|---|
| Separate model for each disease | Each can use the patient's other diseases as inputs, and it scored higher than one combined model |
| Logistic regression | Almost as accurate as gradient boosting and a neural network, and its reasons can be calculated exactly |
| The patient summary follows fixed rules | It repeats only what is recorded. A language model could add something that is not in the record |
| Predictions are saved, not calculated on every visit | Pages open faster, and each result can be traced to the model version that made it |
| A doctor must review before the patient sees a result | A statistical estimate is not a diagnosis |
| Guideline steps are fixed rules with a source | Advice must be traceable. It is not written by an AI |
| Access rules are in the API, not only in the website | Hidden buttons do not protect data |

## Limits

- The system runs on one computer, without HTTPS. It needs HTTPS before it is used over a network.
- The patients are synthetic and the models have not been validated clinically. The system is not for clinical use.
