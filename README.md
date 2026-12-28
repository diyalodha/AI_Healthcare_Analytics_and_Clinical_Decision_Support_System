# Sahetu: AI-Powered Intelligent Healthcare Analytics & Clinical Decision Support Platform

A website for doctors, nurses, patients and hospital staff that estimates the risk of seven diseases and of hospital readmission, shows the reasons behind each estimate, and leaves the decision to the doctor. The models are trained on real public health data; the patients in the database are synthetic.

**Project Type:** Final Year Major Project  
**Domain:** Healthcare Analytics | Artificial Intelligence | Machine Learning | Clinical Decision Support

---

## Overview

The system is called **Sahetu** (सहेतु), Sanskrit for “having a reason”, because every estimate comes with the reasons behind it.

The platform brings patient records, hospital analytics and AI-supported decisions together in one system. It combines a React website, a FastAPI backend, a MySQL database with 25.7 million rows, and eight machine learning models.

It shows how data analysis can help healthcare professionals interpret patient information. It is an academic project and does not replace professional medical judgment.

![AI decision support for one patient](documentation/Images/ai_decision_support.png)

## Key Features

- **Portals for each role:** Doctor, nurse, patient, admin and data analyst each see their own pages and only the data they may see.
- **Risk estimates:** Seven diseases and readmission within 30 days, from models built on the answers of 370,273 survey participants and on 99,340 hospital stays.
- **Explainable AI:** Every estimate comes with the inputs that raised or lowered it (SHAP values).
- **Shown as 100 people:** What really happened to people with a similar estimate, counted among people the model had never seen.
- **Does the model know patients like this?** A warning when few of the people the model learned from resemble the patient.
- **The doctor decides:** Medium and High results are approved, changed or rejected by a doctor before the patient sees them.
- **Next steps from published guidelines:** Fixed rules with a link to their source.
- **Summary in plain words:** The record in a few sentences, put together by fixed rules that only repeat what is recorded.
- **What-if lab, body map, timeline and trends** for each patient.
- **Patient care:** Diagnoses, prescriptions, notes, appointments, follow-ups and notifications.
- **Hospital analytics:** Admissions, departments, beds, lab, pharmacy and model checks.
- **Real data in charts:** Which age groups are most affected by each disease, and how BMI and smoking are linked to it, among 370,273 real survey participants.
- **Three methods compared:** Logistic regression, gradient boosting and a neural network, tested on the same people.
- **Security:** Role-based access, limited database account and an audit log.

## Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Backend | FastAPI, Uvicorn, Pydantic |
| Frontend | React, React Router, Vite; charts drawn with SVG |
| Database | MySQL 8.0 |
| AI & Machine Learning | scikit-learn |
| Explainability | SHAP values |
| Login | Argon2id password hashes, signed tokens in a protected cookie |
| Tests | pytest, Node.js test runner, Playwright, axe-core |
| Data Processing | Python-based ETL and validation scripts |
| Database Analytics | SQL, MySQL Views |
| Demo | Docker Compose, built and tested by GitHub Actions |
| Version Control | Git and GitHub |

## System Architecture

![System architecture](documentation/Images/system_architecture.png)

`documentation/System_Architecture.md` explains the parts and how they work together.

## Project Structure

The repository is organized into backend processing scripts, database definitions, documentation, and supporting resources.

```text
AI_Healthcare_Analytics_and_Clinical_Decision_Support_System/
│
├── backend/
│   ├── app/                  FastAPI application
│   ├── ml/                   Model training and predictions
│   ├── tests/                Automated tests
│   ├── docker_start.py       Starts the Docker demo
│   ├── create_api_user.py    Creates the limited MySQL account
│   ├── setup_login.py        Sets up roles and the first admin
│   ├── setup_decision_support.py  Allows reviews and follow-ups
│   ├── setup_portals.py      Allows the doctor, patient and admin portals
│   ├── dataset_generator/
│   │   ├── generators/
│   │   ├── master_data/
│   │   ├── reference/
│   │   └── main.py
│   │
│   └── etl/
│       ├── Data loading scripts
│       ├── Validation scripts
│       ├── Mapping scripts
│       └── Audit utilities
│
├── frontend/
│   ├── e2e/                  Tests in the browser
│   ├── public/
│   └── src/                  React website
│
├── models/
│   └── trained/              Trained models and their test results
│
├── database/
│   ├── analytics/
│   ├── lookup/
│   ├── schema/
│   └── tables/
│
├── documentation/
│   ├── Architecture/         Word documents
│   ├── Diagrams/             ER diagram for draw.io
│   ├── Images/               Diagrams and screenshots
│   ├── PPT/                  Presentation
│   ├── Reports/              Project report
│   ├── AI_Model_Documentation.md
│   ├── API_Documentation.md
│   ├── Data_Dictionary.md
│   ├── Data_Exploration.md
│   ├── ER_Diagram.md
│   ├── Installation_Guide.md
│   ├── System_Architecture.md
│   ├── Testing_Report.md
│   └── ...
│
├── datasets/
│   └── synthetic/
│
├── Dockerfile
├── docker-compose.yml        Demo with made-up patients
├── requirements.txt
├── .gitignore
└── README.md
```

Some generated datasets and local data files are intentionally excluded from version control.

## Getting Started

`documentation/Installation_Guide.md` describes the installation on Windows step by step, including the data, which is not in Git. The sections below are an overview.

### Quick demo with Docker

With Docker Desktop installed, this starts a separate demo with 400 made-up patients at http://127.0.0.1:8080 (user name `demoadmin`):

```powershell
$env:DEMO_ADMIN_PASSWORD = "at least 8 characters"
docker compose up --build
```

### Prerequisites

Install or configure the following before setting up the project:

- Python 3.11
- MySQL Server
- MySQL Workbench or another MySQL client
- Git
- Node.js 22.22 or later, with npm, to build the website

### 1. Clone the Repository

```bash
git clone https://github.com/diyalodha/AI_Healthcare_Analytics_and_Clinical_Decision_Support_System.git
```

Navigate to the project directory:

```bash
cd AI_Healthcare_Analytics_and_Clinical_Decision_Support_System
```

### 2. Set Up a Python Virtual Environment

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Activate it on macOS or Linux:

```bash
source .venv/bin/activate
```

### 3. Install Dependencies

For the data scripts and the backend API:

```bash
python -m pip install -r requirements.txt
python -m pip install -r backend/requirements.txt
```

### 4. Configure MySQL

1. Start your MySQL Server.
2. Create or configure the project database.
3. Review the SQL scripts in the `database/` directory.
4. Configure the database connection using environment variables.
5. Verify the connection before running any data processing scripts.

Do not commit database passwords or other credentials to GitHub.

Example PowerShell configuration for the current terminal session:

```powershell
$env:MYSQL_HOST = "localhost"
$env:MYSQL_PORT = "3306"
$env:MYSQL_USER = "your_mysql_username"
$env:MYSQL_PASSWORD = "your_mysql_password"
```

Replace the example values with your local MySQL configuration. Set any additional environment variables required by individual scripts.

**Important:** Review SQL scripts before executing them. Some scripts may create, modify, or populate database objects. Do not rerun ETL scripts against an existing database without understanding their effects.

### 5. Database Scripts and Data Processing

The `database/` directory contains SQL scripts for database structures, tables, lookup data, seed data, and analytical views.

To rebuild the database structure, use `database/schema/Current_Schema.sql`, which is exported from the live database. Some older scripts in `database/tables/` no longer match it, and most of them delete the existing table first.

The `backend/etl/` directory contains scripts for data loading, validation, relationship mapping, and auditing.

The `backend/dataset_generator/` directory contains utilities for generating synthetic healthcare data and supporting reference datasets.

Run only the scripts required for your environment and follow the corresponding documentation.

### 6. Frontend and Backend

With the database loaded, set up and start the API from the project root:

```powershell
.venv\Scripts\python.exe backend\create_api_user.py
.venv\Scripts\python.exe -m backend.setup_login
.venv\Scripts\python.exe -m uvicorn backend.app.main:app
```

The two setup scripts are run once. After the risk predictions are saved (see `documentation/AI_Model_Documentation.md`), also run `backend.setup_decision_support` and `backend.setup_portals` once. Interactive API documentation is at http://127.0.0.1:8000/docs. See `documentation/API_Documentation.md` for the endpoints and roles.

Run the tests with:

```powershell
.venv\Scripts\python.exe -m pytest backend\tests
```

Build the website once, and again after changing it:

```powershell
cd frontend
npm.cmd install
npm.cmd run build
```

The API then serves it at http://127.0.0.1:8000 (restart the API after the first build). While changing the website, `npm.cmd run dev` shows changes at once at http://localhost:5173; the API must be running too. `npm.cmd test` runs the website's tests.

To test the whole system on a temporary database with made-up patients, including the website in Chrome and many users at once (about six minutes, no password needed):

```powershell
.venv\Scripts\python.exe -m backend.tests.run_all
```

See `documentation/Testing_Report.md` for the results.

## Database and Data Privacy

This project is intended for academic development, experimentation, and demonstration.

- Use synthetic or appropriately de-identified data.
- Never upload real patient records, personal health information, credentials, or private database dumps.
- Keep `.env` files and local configuration secrets out of version control.
- Follow applicable data protection requirements when handling healthcare information.
- Verify that generated datasets do not contain sensitive information before publishing them.

Large generated datasets and temporary files may be excluded from the repository to keep it manageable.

## Current Development Status

The repository includes:

- Scripts that create the synthetic data, load it, and check it against its source files.
- The database structure, with analytics views.
- A risk model for each of seven diseases and a readmission risk model, trained on real public data, with reasons. See `documentation/AI_Model_Documentation.md`.
- A FastAPI backend with login, role-based access and audit logging. See `documentation/API_Documentation.md`.
- A React website with a portal for each role, in light and dark, also for phones.
- Automated tests of the database, API and website, and a security review. See `documentation/Testing_Report.md`.
- A project report and a presentation in `documentation/`.

AI predictions in the database come from the trained models only where `Created_By` is `ML_MODEL`; the others are synthetic examples.

## Future Enhancements

- Testing the models on patient data from other countries and hospitals.
- Models for the diseases that the survey does not cover, such as heart failure and tuberculosis.
- Lab results and vital signs as inputs, once real data that contains them is available.
- Running the system on a server with HTTPS.
- A summary written by a generative AI, once its answers can be checked and patient data stays protected. The present summary uses fixed rules.

## Limitations and Disclaimer

This platform is an academic project. Predictions and recommendations generated by experimental models may be inaccurate or incomplete and must not be treated as medical diagnoses or treatment instructions.

The system is not a substitute for qualified healthcare professionals, clinical evaluation, or validated medical devices.


GitHub: [@diyalodha](https://github.com/diyalodha)


No license has been specified yet. Unless a license is added to the repository, reuse and redistribution of the project code remain subject to applicable copyright law.
