# Installation Guide

How to install the system on a Windows computer, and how to start it every day. All commands are for PowerShell.

## Start it every day

If everything is installed already, only this is needed:

```powershell
cd "E:\College Final Year\Major Project\Healthcare_AI_Project"
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --port 8000
```

Use your own project folder in the first line. Open http://127.0.0.1:8000 in the browser and log in. Leave the PowerShell window open while you use the website. To stop, press `Ctrl+C` in it.

## Try it with Docker

The quickest way to see the system on another computer. It needs only [Docker Desktop](https://www.docker.com/products/docker-desktop/), which is free for personal and educational use, and about 3 GB of disk space. The demo has its own database with 400 made-up patients. It never touches a MySQL server that is already installed, and it does not contain the full data of the project.

In the project folder, with a password of your choice (at least 8 characters):

```powershell
$env:DEMO_ADMIN_PASSWORD = "your password"
docker compose up --build
```

The first start takes several minutes. When `Ready` appears, open http://127.0.0.1:8080 and log in as `demoadmin`. Only this computer can open the address. Create the other users under **Users**.

| Command | What it does |
|---|---|
| `Ctrl+C`, or `docker compose down` | Stops the demo and keeps its data |
| `docker compose up` | Starts it again. The password of the first start stays valid |
| `docker compose down -v` | Stops the demo and deletes its own data, so that the next start is a new one |

## Install it on a new computer

### 1. Programs

| Program | Version |
|---|---|
| [Python](https://www.python.org/downloads/) | 3.11 (tested with 3.11.9) |
| [MySQL Community Server](https://dev.mysql.com/downloads/mysql/) | 8.0 (tested with 8.0.46) |
| [Node.js](https://nodejs.org/) | 22.22 or later (tested with 24.18) |
| [Git](https://git-scm.com/) | Any recent version |
| Google Chrome or Edge | Any recent version |

Keep the MySQL root password in a safe place. The setup scripts ask for it and never save it.

### 2. Project

```powershell
git clone https://github.com/diyalodha/AI_Healthcare_Analytics_and_Clinical_Decision_Support_System.git
cd AI_Healthcare_Analytics_and_Clinical_Decision_Support_System
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r backend\requirements.txt
```

Run all following commands from this project folder.

### 3. Database

The data (25.7 million rows) is too large for GitHub. Restore it from the backup file made on the first computer, `healthcare_ai_db.sql`.

> **Only on a new computer.** Restoring replaces the tables of a database with the same name.

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p -e "CREATE DATABASE healthcare_ai_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p healthcare_ai_db -e "source D:/backup/healthcare_ai_db.sql"
```

Replace `D:/backup/` with the folder of the backup, written with `/`. If the first command says that the database exists, stop and check what is in it.

To make a new backup on the first computer (this only reads):

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe" -u root -p --single-transaction --result-file="F:\healthcare_ai_db.sql" healthcare_ai_db
```

**Without a backup**, create the empty tables with `source database/schema/Current_Schema.sql`, create the data with `backend/dataset_generator/`, and load it with the numbered scripts in `backend/etl/`. This takes much longer than restoring a backup, and new data is not identical to the original. Read `Dataset_Documentation.md` first.

### 4. Models

The trained models in use come with the project, so there is nothing to do.

To train them again, download the public data as described in `AI_Model_Documentation.md`. The training scripts never replace a model, so move the old result files away first:

```powershell
mkdir models\old
move models\trained\multi_disease_risk_v1 models\old
move models\trained\readmission_risk_v1.json models\old
.venv\Scripts\python.exe -m backend.ml.train_multi_disease_risk
.venv\Scripts\python.exe -m backend.ml.train_readmission_risk
.venv\Scripts\python.exe -m backend.ml.compare_people
```

Each script takes about a minute. In a test on a separate copy of the project, the newly trained models had exactly the same test results (AUC) as the original ones. The last script matches the website's picture of 100 people to the new files.

### 5. Setup scripts

Run these once, in this order. Each asks for the MySQL root password.

| Command | What it does |
|---|---|
| `.venv\Scripts\python.exe backend\create_api_user.py` | Creates the limited MySQL account of the API and the file `.env` |
| `.venv\Scripts\python.exe -m backend.setup_login` | Adds the roles and asks for the first admin's name and password |
| `.venv\Scripts\python.exe -m backend.setup_decision_support` | Allows reviews and follow-ups |
| `.venv\Scripts\python.exe -m backend.setup_portals` | Allows patient logins, visits, diagnoses, prescriptions, notes and notifications |

A restored backup already contains the roles and accounts, and the scripts skip what is there. Only if the database has no predictions yet, run this before the last two:

```powershell
.venv\Scripts\python.exe -m backend.ml.predict_patients --apply
```

### 6. Website

```powershell
cd frontend
npm.cmd install
npm.cmd run build
cd ..
```

Now start the system as described at the top.

### 7. Check the installation

```powershell
.venv\Scripts\python.exe -m backend.tests.run_all
```

This takes about six minutes, needs no password and does not touch the project database. The last line must be `FULL TEST: PASSED`.

## Accounts and passwords

1. Log in as admin and open **Users** to create accounts for staff, or **Patient directory** to create a patient's login.
2. Give the person the username and the password. They use it from then on; it does not expire.
3. Anyone can change their own password under **My account**. A password needs at least 8 characters.

If someone forgets the password, the admin sets a new one under **Users**. After five wrong passwords, an account is locked for 15 minutes.

## Update

After getting new code:

```powershell
git pull
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm.cmd install
npm.cmd run build
cd ..
```

Then restart the API, and press `Ctrl+F5` in the browser.

## Problems

| Message or problem | Solution |
|---|---|
| The page does not open | Start the API and leave its window open |
| "Access denied for user" in a setup script | The MySQL root password was wrong. Run the script again |
| The API reports that the database is unavailable | Start the service `MySQL80` in the Windows app **Services** |
| "Not available yet" on a page | Run `backend.setup_portals`, then restart the API |
| A model is unavailable | A file is missing in `models\trained`. Run `git restore models/trained` |
| `.env already exists` | The API account was created before. Go on with the next script |
| Port 8000 is in use | The API is already running in another window. Use that one, or stop it with `Ctrl+C` |
| The website looks old after an update | Build it again, restart the API and press `Ctrl+F5` |
| Python or npm cannot be found | Install it, then open a new PowerShell window |
