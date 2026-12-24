# API Documentation

The backend is a FastAPI application in `backend/app/`. While it is running, interactive documentation is at http://127.0.0.1:8000/docs.

All data is synthetic. The API is for academic demonstration only, not for clinical use.

## Login

`POST /api/v1/auth/login` takes a username and password as form data and returns a token. Send it with every other request:

```text
Authorization: Bearer <token>
```

- A token lasts 30 minutes.
- Five wrong passwords lock the account for 15 minutes.
- Logging out, changing a password or being deactivated ends all of that user's logins.
- A temporary password set by an admin must be changed at first login.

## Roles

| Role | Patient records | Manage users |
|---|---|---|
| Admin | No | Yes |
| Doctor | Own patients only | No |
| Nurse | All patients | No |
| Data Analyst | No | No |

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
| GET | `/patients` | List patients; filter by `search`, `gender`, `risk_category`, `status` | Doctor, Nurse |
| GET | `/patients/{patient_id}` | Patient details | Doctor, Nurse |
| GET | `/patients/{patient_id}/admissions` | Admissions | Doctor, Nurse |
| GET | `/patients/{patient_id}/diagnoses` | Diagnoses | Doctor, Nurse |
| GET | `/patients/{patient_id}/prescriptions` | Prescriptions with medicines | Doctor, Nurse |
| GET | `/patients/{patient_id}/lab-results` | Lab results | Doctor, Nurse |
| GET | `/patients/{patient_id}/vital-signs` | Vital signs | Doctor, Nurse |
| GET | `/departments` | Departments | Logged in |
| GET | `/doctors` | List doctors; filter by `search`, `specialization`, `department_id` | Logged in |
| GET | `/doctors/{doctor_id}` | Doctor details | Logged in |
| GET | `/users` | List accounts | Admin |
| POST | `/users` | Create an account | Admin |
| PATCH | `/users/{user_id}/status` | Activate or deactivate an account | Admin |
| POST | `/users/{user_id}/reset-password` | Set a temporary password | Admin |
| GET | `/audit-log` | Audit log; filter by `username`, `record_id`, `action_type` | Admin |

Except for `/departments`, lists are returned in pages. Use `page` (from 1) and `page_size` (1 to 100, default 20). The response contains `items`, `total`, `page` and `page_size`.

## Errors

| Status | Meaning |
|---|---|
| 400 | The request is not allowed, for example a wrong current password |
| 401 | Not logged in, login failed, or the token is no longer valid |
| 403 | The role does not allow this, or a temporary password must be changed |
| 404 | Not found, or the patient is not one of this doctor's patients |
| 409 | The username or email is already in use |
| 422 | Invalid input |
| 503 | The database is unavailable, or login has not been set up |

## Privacy

Patient responses leave out government ID, phone, email, street address and emergency contacts. Logins, account changes and patient record access, including refused attempts, are saved in `audit_log`.
