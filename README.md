# AI-Powered Intelligent Healthcare Analytics & Clinical Decision Support Platform

An AI-powered healthcare analytics and clinical decision support platform designed to organize healthcare data, support clinical analysis, and provide data-driven insights using machine learning, deep learning, and explainable AI.

**Project Type:** Final Year Major Project  
**Domain:** Healthcare Analytics | Artificial Intelligence | Machine Learning | Clinical Decision Support

---

## Overview

The **AI-Powered Intelligent Healthcare Analytics & Clinical Decision Support Platform** aims to integrate healthcare data management, analytics, and AI-driven decision support into a unified system.

The project combines a Python-based backend, a MySQL database, and AI technologies to support healthcare data processing, disease risk analysis, clinical insights, and explainable predictions.

The platform is designed to demonstrate how artificial intelligence and data analytics can assist healthcare professionals in interpreting patient-related information and making informed decisions. It is intended as an academic project and does not replace professional medical judgment.

## Key Features

- **Healthcare Data Management:** Structured storage and organization of healthcare-related information using MySQL.
- **Healthcare Analytics:** Data processing, validation, and analytical views for exploring healthcare information.
- **Disease Risk Prediction:** AI and machine learning approaches for analyzing health-related patterns and estimating potential risks.
- **Clinical Decision Support:** Data-driven recommendations intended to support clinical analysis.
- **Explainable AI (XAI):** Support for making AI-generated insights more interpretable.
- **Patient Health Analysis:** Analysis of patient information, diagnoses, and clinical indicators.
- **ETL Pipeline:** Python-based scripts for data loading, validation, mapping, and processing.
- **Synthetic Data Support:** Tools for generating and working with synthetic healthcare datasets for development and testing.

*Feature availability depends on the implementation and configuration of the relevant modules.*

## Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Backend Framework | FastAPI |
| Frontend | React, Vite |
| Database | MySQL |
| AI & Machine Learning | scikit-learn |
| Explainability | SHAP values |
| Generative AI | Planned |
| Data Processing | Python-based ETL and validation scripts |
| Database Analytics | SQL, MySQL Views |
| Version Control | Git and GitHub |

## System Architecture

The platform follows a modular architecture in which the frontend, backend, database, and AI components work together.

```text
                User / Healthcare Professional
                            |
                            v
                    React.js Frontend
                            |
                            v
                    Python / FastAPI
                            |
             +--------------+--------------+
             |              |              |
             v              v              v
       Data Processing   AI / ML       Analytics
         and ETL        Components     and Insights
             |              |              |
             +--------------+--------------+
                            |
                            v
                       MySQL Database
                            |
                            v
               Structured Healthcare Data
```

This diagram represents the intended high-level architecture. Actual component connections depend on the modules implemented in the project.

## Project Structure

The repository is organized into backend processing scripts, database definitions, documentation, and supporting resources.

```text
AI_Healthcare_Analytics_and_Clinical_Decision_Support_System/
│
├── backend/
│   ├── app/                  FastAPI application
│   ├── ml/                   Model training and predictions
│   ├── tests/                Automated tests
│   ├── create_api_user.py    Creates the limited MySQL account
│   ├── setup_login.py        Sets up roles and the first admin
│   ├── setup_decision_support.py  Allows reviews and follow-ups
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
│   ├── public/
│   └── src/                  React website
│
├── database/
│   ├── analytics/
│   ├── lookup/
│   ├── schema/
│   └── tables/
│
├── documentation/
│   ├── Architecture/
│   ├── AI_Model_Documentation.md
│   ├── API_Documentation.md
│   ├── Data_Dictionary.md
│   ├── Database_Architecture.md
│   └── System_Architecture.md
│
├── datasets/
│   └── synthetic/
│
├── requirements.txt
├── .gitignore
└── README.md
```

Some generated datasets and local data files are intentionally excluded from version control.

## Getting Started

### Prerequisites

Install or configure the following before setting up the project:

- Python 3.10 or a compatible version supported by the project's dependencies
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

- Python-based healthcare dataset generation utilities.
- ETL scripts for healthcare data loading and validation.
- SQL database schema and table definitions.
- Lookup and seed data scripts.
- Analytics views and audit utilities.
- Technical documentation and architecture diagrams.

- A FastAPI backend with login, role-based access control, user management and audit logging.

- A risk model for seven diseases and a readmission risk model, trained on real public data, with reasons for the risks they flag. See `documentation/AI_Model_Documentation.md`.

- Clinical decision support in the API: risk estimates with reasons, doctors' reviews and follow-ups. See `documentation/API_Documentation.md`.

- A React website for patients, doctors, nurses, admins and data analysts: a dashboard for each role, reviews, patient records, risk charts with reasons, a body map, a what-if lab, timelines, trends, an AI decision support centre, diagnoses, prescriptions, notes, appointments, notifications, printable health reports, alerts, lab and pharmacy overviews, light and dark themes, user management, audit log and analytics.

- Automated tests of the database, API and website, and a security review. See `documentation/Testing_Report.md`.

AI predictions in the database come from the trained models only where `Created_By` is `ML_MODEL`; the others are synthetic examples.

## Future Enhancements

Potential improvements include:

- Adding risk models for more diseases.
- Adding more analytics, such as trends over time.
- Adding deployment.
- Adding model performance monitoring and reproducible evaluation workflows.

## Limitations and Disclaimer

This platform is an academic project. Predictions and recommendations generated by experimental models may be inaccurate or incomplete and must not be treated as medical diagnoses or treatment instructions.

The system is not a substitute for qualified healthcare professionals, clinical evaluation, or validated medical devices.


GitHub: [@diyalodha](https://github.com/diyalodha)


No license has been specified yet. Unless a license is added to the repository, reuse and redistribution of the project code remain subject to applicable copyright law.
