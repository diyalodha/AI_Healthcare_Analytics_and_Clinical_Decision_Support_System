# API Documentation

The backend is a FastAPI application in `backend/app/`. While it is running, interactive documentation is at http://127.0.0.1:8000/docs.

All data is synthetic. The API is for academic demonstration only, not for clinical use.

## Login

`POST /api/v1/auth/login` takes a username and password as form data and returns a token. Send it with every other request:

```text
Authorization: Bearer <token>
```

- The website does not see the token. It sends the header `X-Requested-With: website`, and then gets the token as a cookie that scripts and other websites cannot use.
- A token lasts 30 minutes.
- Spaces in the username are ignored.
- Five wrong passwords lock the account for 15 minutes.
- Logging out, changing a password or being deactivated ends all of that user's logins.
- The password set by an admin stays valid until the user or an admin changes it. It needs at least 8 characters.

## Roles

| Role | Patient records | Risk estimates | Review and plan follow-ups | Manage users |
|---|---|---|---|---|
| Admin | No | No | No | Yes |
| Doctor | Own patients only | Own patients only | Own patients only | No |
| Nurse | All patients | All patients | No | No |
| Data Analyst | No | No | No | No |
| Patient | Own record only | Only results a doctor approved or changed | No | No |

An admin can list the registered patients with name, age, city and status only. For appointments, an admin does not see the medical reason.

A patient never sees a doctor's notes or comments, or results that are waiting or rejected.

Every role except Patient can see the analytics, which contain only totals and model results. In the table below, "Everyone" and "Logged in" mean staff for the hospital overview, lab, pharmacy, department, doctor and analytics pages.

A doctor's own patients are those the doctor has admitted, diagnosed or prescribed for.

## Endpoints

All paths except `/health` start with `/api/v1`.

| Method | Path | Purpose | Who |
|---|---|---|---|
| GET | `/health` | Check the API and database | Anyone |
| POST | `/auth/login` | Log in | Anyone |
| GET | `/auth/me` | Current user | Logged in |
| POST | `/auth/logout` | Log out everywhere | Logged in |
| POST | `/auth/change-password` | Change own password | Logged in |
| GET | `/patients` | List patients; filter by `search` (first, last or full name), `age`, `gender`, `risk_category`, `status`; `sort` by `name`, `born` or `city` | Doctor, Nurse |
| GET | `/patients/{patient_id}` | Patient details | Doctor, Nurse |
| GET | `/patients/{patient_id}/admissions` | Admissions | Doctor, Nurse |
| GET | `/patients/{patient_id}/diagnoses` | Diagnoses | Doctor, Nurse |
| GET | `/patients/{patient_id}/prescriptions` | Prescriptions with medicines | Doctor, Nurse |
| GET | `/patients/{patient_id}/lab-results` | Lab results | Doctor, Nurse |
| GET | `/patients/{patient_id}/vital-signs` | Vital signs | Doctor, Nurse |
| GET | `/patients/{patient_id}/risks` | All risk estimates; Medium and High disease results and readmission include reasons | Doctor, Nurse |
| GET | `/patients/{patient_id}/risks/{disease}` | One disease estimate with its reasons, including Low | Doctor, Nurse |
| GET | `/patients/{patient_id}/familiarity` | How many of the people the disease models learned from resemble the patient | Doctor, Nurse |
| GET | `/patients/{patient_id}/what-if` | Disease estimates today, and with other inputs (`age`, `bmi`, `smoking`, `switched`); saves nothing | Doctor, Nurse |
| GET | `/risk-reviews` | Results waiting for review, with counts; filter by `risk`, `level` | Doctor |
| POST | `/risk-reviews/{result_id}` | Approve a result, reject it, or change its level | Doctor |
| GET | `/risk-feedback` | The doctor's own earlier reviews | Doctor |
| GET | `/patients/{patient_id}/prediction-history` | Every saved run of the models for a patient | Doctor, Nurse |
| GET | `/patients/{patient_id}/suggestions` | Steps from published guidelines that fit the record | Doctor, Nurse |
| POST | `/patients/{patient_id}/suggestions/{key}` | Accept, change or reject a step | Doctor |
| GET | `/patients/{patient_id}/allergies`, `/vaccinations`, `/discharge-summaries` | More of the record | Doctor, Nurse, the patient |
| GET | `/diseases` | Diseases that can be diagnosed | Logged in |
| POST | `/patients/{patient_id}/diagnoses` | Add a diagnosis | Doctor |
| PATCH | `/diagnoses/{diagnosis_id}` | Change the status of a diagnosis | Doctor |
| POST | `/patients/{patient_id}/prescriptions` | Add a prescription with its medicines | Doctor |
| PATCH | `/prescriptions/{prescription_id}` | Change the status of a prescription | Doctor |
| GET, POST | `/patients/{patient_id}/notes` | Read or write clinical notes | Doctor; a nurse can read |
| GET | `/appointments` | Visits, limited to the user's own for a doctor or patient | Everyone except analysts |
| POST | `/patients/{patient_id}/appointments` | Book a visit for a patient | Doctor |
| POST | `/me/appointments` | Book a visit to a doctor who has treated the patient | Patient |
| GET | `/doctors/{doctor_id}/free-times` | Free times of a doctor on a `day` | Logged in; a patient only for their own doctors |
| PATCH | `/appointments/{appointment_id}` | Move or cancel a visit, or record that it took place | Doctor, Patient, Admin |
| GET | `/notifications` | The user's messages | Doctor, Patient |
| POST | `/notifications/read` | Mark messages as read | Doctor, Patient |
| GET | `/notifications/summary` | How many messages of each kind were sent and read | Admin |
| GET | `/me/profile` | Contact details, emergency contact and insurance | Patient |
| GET | `/me/doctors` | Doctors who have treated the patient | Patient |
| GET | `/me/insights` | Reviewed estimates and accepted steps | Patient |
| POST | `/me/refills` | Ask the doctor for more of a medicine | Patient |
| GET | `/overview` | Numbers for the hospital dashboard: patients, doctors, beds, and the latest 30 days of admissions | Everyone |
| GET | `/alerts` | What needs the user's attention, such as High results to review or locked accounts | Everyone |
| GET | `/lab-tests` | Lab tests with normal ranges and the number of results | Everyone |
| GET | `/medications`, `/medications/summary` | Find medicines, and how often they were prescribed | Everyone |
| GET | `/follow-ups` | Upcoming follow-ups, or with `overdue=true` those whose date has passed: the ones a doctor planned, or all for a nurse | Doctor, Nurse |
| GET | `/patients/{patient_id}/follow-ups` | Planned follow-ups | Doctor, Nurse |
| POST | `/patients/{patient_id}/follow-ups` | Plan a follow-up | Doctor |
| PATCH | `/follow-ups/{followup_id}` | Record the outcome of a follow-up, once | Doctor |
| GET | `/analytics/totals` | Patients by age, and Medium and High results by risk; counted again after ten minutes | Logged in |
| GET | `/analytics/models` | Test results of each model, with its confusion matrix, and by estimated risk, sex and age | Logged in |
| GET | `/analytics/high-by-age` | Patients with a High estimate for at least one disease, by age; counted again after ten minutes | Logged in |
| GET | `/analytics/comparison` | Test results of the models in use beside gradient boosting and a neural network | Logged in |
| GET | `/analytics/exploration` | Counts of the real public data by age, sex, BMI, smoking and earlier hospital stays | Logged in |
| GET | `/analytics/predictions` | When the models last ran, for how many patients, and how often doctors agreed | Logged in |
| GET | `/analytics/stays` | Admissions and discharges by month, and length of stay; counted again after ten minutes | Logged in |
| GET | `/analytics/lab` | Lab results below and above their normal range, by test and year; counted again after ten minutes | Logged in |
| GET | `/analytics/hospital` | Admissions by year, department and type, patients by gender, and common diagnoses; counted again after ten minutes | Logged in |
| GET | `/departments` | Departments | Logged in |
| GET | `/doctors` | List doctors; filter by `search`, `specialization`, `department_id`; `sort` by `name`, `specialization` or `department` | Logged in |
| GET | `/doctors/{doctor_id}` | Doctor details | Logged in |
| GET | `/users` | List accounts | Admin |
| GET | `/users/summary` | Accounts by role, and logins, failed logins and refused requests in the last 24 hours | Admin |
| POST | `/users` | Create an account | Admin |
| PATCH | `/users/{user_id}` | Change the username or full name | Admin |
| PATCH | `/users/{user_id}/status` | Activate or deactivate an account | Admin |
| POST | `/users/{user_id}/reset-password` | Set a new password | Admin |
| PATCH | `/doctors/{doctor_id}` | Change the department, availability or status of a doctor | Admin |
| GET | `/patient-directory` | Name, age, city and status of patients, without medical or contact details; `search`, `age`, `status`, `sort` | Admin |
| GET | `/roles` | What each role may do | Admin |
| GET | `/system` | Database, table sizes and model files | Admin |
| GET | `/audit-log` | Audit log; filter by `username`, `record_id`, `action_type`, `from` and `to` | Admin |

Except for `/departments` and the analytics, lists are returned in pages. Use `page` (from 1) and `page_size` (1 to 100, default 20). The response contains `items`, `total`, `page` and `page_size`.

A patient's admissions, diagnoses, prescriptions, lab results and vital signs can be limited to certain days with `from` and `to` (for example `2025-01-31`); both days are included. Where a list can be sorted, a minus sign reverses the order: `sort=-born`.

## Clinical decision support

The risk estimates come from the trained models described in `AI_Model_Documentation.md`. The synthetic example predictions in the database are never shown.

- **An estimate is not a diagnosis**, and Low does not rule a disease out. Diseases already recorded for a patient are not estimated.
- **Order of the review list:** High before Medium, then by how many times higher the risk is than the average in the training data.
- **Reviews:** a doctor approves, rejects or changes the level of each Medium or High result once; rejecting and changing need a comment. The decision is saved with the result and in `ai_feedback`. It never adds a diagnosis and never changes the estimate: a changed level is shown next to the model's own.
- **Guideline steps** are fixed rules in `backend/app/guidelines.py`, each with a link to its source (USPSTF, AHA/ASA, GOLD, GINA, KDIGO, AHRQ). They are not AI output, and the patient sees them only after a doctor has accepted or changed them.
- **No confidence value** is shown for one patient, because the models do not produce one. How reliable they are in general is under `/analytics/models`.
- **`similar`** in an estimate says how many people in the test data had a similar estimate, and how many of them had the disease or were readmitted. It is `null` if the counts belong to another version of the model, and for a patient also if the doctor changed the level.
- **Familiarity** warns when fewer than 30 of the people the models learned from resemble the patient. See `AI_Model_Documentation.md`.
- **Reasons for Low estimates** are not saved, so the model works them out on request. If the patient's record has changed and the estimate no longer matches, the API returns 409 instead of wrong reasons. The API loads the models in the background when it starts, which takes a few seconds.
- **Follow-ups** can be linked to the result that led to them with `result_id`.

Example review:

```json
{"decision": "Rejected", "comments": "Recent tests were normal.", "explanation_helpful": true}
```

Setup, once, after `backend.setup_login` and after the predictions are saved:

```powershell
.venv\Scripts\python.exe -m backend.setup_decision_support
```

## Portals

The doctor, patient and admin portals need one more setup step. Run it once, and again after an update that adds permissions:

```powershell
.venv\Scripts\python.exe -m backend.setup_portals
```

It lets a login belong to a patient, adds the role Patient, and lets the API account read which beds are occupied and add appointments, notifications, diagnoses, prescriptions, clinical notes and recommendations. It also lets it read allergies, vaccinations, discharge summaries and insurance, and record the outcome of a follow-up. The API account still cannot delete anything. It is safe to run again. Until then, the pages that need it answer 503 with "Not available yet".

An admin creates a patient's login in the patient directory. There are no patient logins by default.

The tables of appointments and notifications start empty and fill up through use. The clinical notes and recommendations that came with the example data are synthetic, so the website never shows them; it shows only those written in the website.

## Website

If `frontend/dist` has been built, the API also serves the website at http://127.0.0.1:8000. The website keeps its login in a cookie until the browser is closed, for at most 30 minutes, and its tabs share one login. It hides pages a role cannot use, but the API makes the actual decision for every request.

| Feature | What it does |
|---|---|
| Light, dark and automatic theme | Light is the default. Automatic follows the computer. The choice is kept in the browser |
| Alerts (bell) | Lists what needs attention, with a link to the page. Checked again every two minutes |
| Small menu | The side menu can shrink to icons. The choice is kept in the browser |
| Hospital dashboard | Patients, admissions, doctors, beds and appointments, with charts of the latest 30 days that have records |
| Lab and Pharmacy | Tests and medicines, and how often they were used. Stock is not shown, because there are no stock records |
| Quick search (Ctrl+K) | Opens a page or patient, or changes the theme, from anywhere |
| Body map | Shows the disease estimates on a drawing of the body |
| What-if lab | Runs the trained models again with another age, BMI, smoking status or recorded diseases. It shows how the models react, not what a treatment would achieve |
| Timeline | Diagnoses, admissions, prescriptions and follow-ups in one list, newest first |
| Trends | Charts of vital signs and of the most frequent lab tests, with the normal range recorded on the results |
| AI decision support | Estimates, reasons, review, guideline steps, earlier runs and the doctor's feedback for one patient on one page |
| Show as 100 people | Draws how many of 100 people with a similar estimate had the disease |
| Does the model know patients like this? | Warns the doctor when the patient is unlike the people the model learned from |
| Patient overview | Latest vital signs with a normal range and a small trend, lab results on their normal range, current medicines and allergies |
| Health report | A page to print or save as a PDF |
| Download | Saves a list as a CSV file, up to 1,000 rows, without internal numbers |
| Print summary | Prints a patient's details, estimates and reasons, or saves them as a PDF |
| Model checks in Analytics | Whether estimates come true, and how many cases each model finds by sex and age |

## Errors

| Status | Meaning |
|---|---|
| 400 | The request is not allowed, for example a wrong current password |
| 401 | Not logged in, login failed, or the token is no longer valid |
| 403 | The role does not allow this |
| 404 | Not found, or the patient is not one of this doctor's patients |
| 409 | The username or email is already in use, the patient already has a login, the time of a visit is taken, the result was already reviewed, or the reasons no longer match the patient's record |
| 422 | Invalid input |
| 503 | The database or model is unavailable, or login has not been set up |

## Privacy

Patient responses leave out government ID, phone, email, street address and emergency contacts. Only the patient can read their own contact details, in `/me/profile`. Logins, account changes and patient record access, including refused attempts, reviews and follow-ups, are saved in `audit_log`.
