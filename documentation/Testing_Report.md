# Testing Report

Results of 28 December 2026, on the development laptop (Windows 11, MySQL 8.0.46, Python 3.11.9, Node.js 24.18, Chrome).

## How to repeat the tests

From the project root:

```powershell
.venv\Scripts\python.exe -m backend.tests.run_all
```

This takes about six minutes and needs no password. It starts its own MySQL server in `.test_server/`, creates the project's tables, adds 400 made-up patients, scores them with the trained models, runs every test and removes the server again. It never connects to the project database. The made-up patients are used for testing only, never for training.

## Results

| Test | What it covers | Result |
|---|---|---|
| API and database | 315 tests of login, roles, patient records, risk estimates, the comparison with real people, the what-if lab, reviews, guideline steps, diagnoses, prescriptions, notes, appointments, notifications, follow-ups, audit log, models and the figures of the real data | All passed |
| Website functions | 21 tests of dates, ages, totals, trends, normal ranges, current medicines, downloads, the patient summary and the wording of reasons | All passed |
| Browser | 23 tests that use the website in Chrome as admin, doctor, nurse, data analyst and patient | All passed |
| Many users at once | 40 users for 12 seconds, 760 requests | No failures, and no doctor or patient saw a record they may not see |

The browser tests also check every page they visit for script errors, content wider than the screen, and accessibility problems (axe-core). Two of them use a phone-sized screen in dark mode.

The number of requests depends on what else the laptop is doing: earlier full runs answered between 211 and 1,494. In a direct comparison on the same server, the first version of the website and the current one answered the same number (about 950 in 12 seconds). With the what-if lab, which runs seven models for each request, it was 432. This was measured with 400 patients. It does not show how many users the full database can serve.

## Checks on the full database

| Check | Result |
|---|---|
| API tests that only read (the others need the test server) | 277 passed, 38 skipped |
| Links between tables | 25,748,016 rows, none pointing to a missing record |
| Comparison with the source files | See `Source_Comparison_Report.md` |
| List of results waiting for review | 1.4 to 1.9 seconds |
| Analytics totals | About 6 seconds the first time, then stored for ten minutes |
| Patients with a High estimate by age | About 4 seconds the first time, then stored for ten minutes |
| Counting all 3,000,000 lab results by test and year | About 7 seconds the first time, then stored for ten minutes |

## Docker demo

Docker is not installed on the development laptop, so the images were **not built or run there**. The start script of the demo was tested without Docker, on a temporary MySQL server: the first start filled the database and the admin could log in, and a second start kept the same 400 patients. The file `.github/workflows/docker.yml` builds the demo on GitHub and logs in to it whenever the `main` branch changes; the result is on the **Actions** page of the repository.

## Security review

| Risk | Protection | Checked by |
|---|---|---|
| Use without a login | Every route except login, the health check and the API documentation needs one | A test calls every route |
| Seeing or doing more than a role allows | The API checks the role, and for doctors also the patient, on every request | Tests for each role and for another doctor's patients |
| Guessing passwords | An account locks for 15 minutes after five failures, also when the guesses arrive at the same time | Tests |
| Stolen passwords or logins | Passwords are stored as Argon2id hashes. Logins end after 30 minutes, and on logout, password change or deactivation | Tests with forged, expired and ended logins |
| Stealing the website's login, or using it from another website | The login is a cookie that scripts cannot read and that the browser does not send for other websites. The API also requires a header that other websites cannot add | Tests |
| SQL injection | User input is always sent separately from the SQL | Test, and a review of all SQL in the API |
| Harmful text in comments | The website shows it as plain text and only runs its own scripts | Browser test |
| Misuse of the API's database account | It can only change the columns it needs. It cannot delete, or change predictions or the audit log | Tests |
| Changed model files | A model file is loaded only if its checksum matches | Test |
| Patient data kept by the browser | API answers are marked as not to be stored, and logging out clears the login | Tests |
| Passwords in the repository | `.env` is excluded | Search of the tracked files |
| Known weaknesses in packages | npm packages: none. Python packages: none in those the system uses, but the installed `pip` 24.0 and `setuptools` 65.5.0 are outdated | `npm audit` and the OSV database |

## Problems found and fixed

- Searching while the first patient list was loading could leave an empty page.
- Two tables had a column without a title, which screen readers cannot announce.
- Wide tables could not be scrolled with the keyboard on a small screen.
- The sliders of the what-if lab had no name for screen readers.
- The first user of the models after a start waited four to five seconds. They are now loaded in the background.

## Known limits

- The system runs on one computer without HTTPS. It needs HTTPS before it is used over a network.
- Someone who knows a username can lock that account for 15 minutes by entering wrong passwords.
- A doctor's review is final and cannot be undone in the website.
- The browser tests use Chrome (or Edge if Chrome is missing), not Firefox or Safari.
- The source data is synthetic. In 77,612 of the 2,000,000 vital sign records (3.9%) the lower blood pressure is not below the upper one, which is impossible. The data was not changed; the website marks such a value with "Check reading".
- These tests check the software. They are not a clinical validation. For the accuracy of the models, see `AI_Model_Documentation.md`.
