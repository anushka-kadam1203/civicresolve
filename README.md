# CivicResolve

**CivicResolve** is an AI-powered Municipal Complaint Priority, Ward-Wise Routing, and Resolution Management System built with **Python (Flask)**, **MySQL**, and **scikit-learn (TF-IDF + Random Forest)**, tailored for Pune Municipal Corporation (PMC) administrative wards.

---

## Key Features

- **Unified Role-Based Authentication (`/login`)**
  - Single minimal login page that authenticates credentials against MySQL and automatically detects the user's role (`admin`, `officer`, or `citizen`) to route them to their dedicated portal.
  - **Single Admin Enforcement**: Only one Admin account is permitted (enforced at both the backend API and MySQL level via `uniq_single_admin`).
  - **Officer Management**: Officers cannot self-register; accounts are created and assigned to specific PMC wards exclusively by the Admin.
  - **Citizen Self-Registration**: Citizens can register via **Register as Citizen**, select their PMC ward office, file complaints, upload evidence images, track live audit timelines, and submit feedback.
- **Ward-Wise Complaint Management & Strict RBAC**
  - Covers **15 PMC administrative ward offices** mapped from **54 Pune localities**.
  - **Admin (`/admin`)**: Views and manages complaints across all 15 wards, filters ward-wise, views ward statistics, registers/edits officers, reassigns officer wards, and assigns complaints to eligible same-ward officers.
  - **Officer (`/officer`)**: Scoped strictly to their assigned ward on both frontend and backend APIs (cross-ward complaint, status, assignment, comment, image, and analytics requests are rejected with `403`).
  - **Citizen (`/citizen`)**: Files complaints with photo evidence, views AI priority triage, tracks real-time status history, and rates resolved complaints.
- **Hybrid AI Priority Assessment**
  - Combines domain safety heuristics (critical hazard patterns such as open manholes, live wires, gas leaks, and severe flooding) with a trained **TF-IDF + Random Forest** classifier (`priority_model.joblib`) to assign priority (`Low`, `Medium`, `High`, `Critical`), risk score, and recommended department.
- **Analytics & Notifications (`/analytics`)**
  - Live resolution balance, category breakdown, priority distribution, turnaround time, resident satisfaction score, and ward-level summaries (full-city + ward filter for Admin; locked to assigned ward for Officers).

---

## Tech Stack

- **Backend**: Python, Flask, Flask-CORS, Werkzeug (`scrypt`/`pbkdf2` password hashing)
- **Database**: MySQL (`mysql-connector-python`, `python-dotenv`)
- **Machine Learning**: `scikit-learn`, `joblib`, `pandas`
- **Frontend**: HTML5, Tailwind CSS (CDN), Vanilla JavaScript

---

## Project Structure

```text
CivicResolve_completed/
├── app.py                              # Flask application, RBAC, REST APIs, and route guards
├── db.py                               # MySQL connection helper using .env configuration
├── ai_priority.py                      # Hybrid NLP rules + Random Forest priority engine
├── train_model.py                      # Trains TF-IDF + RandomForestClassifier on 1,100 rows
├── test_model.py                       # Evaluates 80/20 stratified holdout performance
├── create_user.py                      # CLI helper to create staff accounts locally
├── add_complaint_ward_office.sql       # Migration adding ward_office column and index
├── municipal_training_set_1100.csv     # Training dataset (1,100 labeled municipal complaints)
├── priority_model.joblib               # Trained scikit-learn pipeline
├── evaluation_report.json              # Holdout metrics and model configuration
├── requirements.txt                    # Python dependencies
├── .env.example                        # Environment variable template
├── CivicResolve.postman_collection.json# Postman API test collection
├── index.html                          # Minimal unified login & Citizen registration page
├── citizen.html                        # Citizen dashboard & complaint tracking portal
├── officer.html                        # Ward-scoped Municipal Officer portal
├── admin.html                          # Municipal Admin portal (All wards & Manage Officers)
├── analytics.html                      # Real-time municipal analytics dashboard
└── uploads/                            # Uploaded complaint evidence images
```

---

## Database Schema Overview

MySQL database: `civicresolve_db` (10 tables):

- `users` (`user_id`, `full_name`, `email` `UNIQUE`, `password_hash`, `role` `ENUM('citizen','officer','admin')`, `ward_office`, `single_admin_guard` `UNIQUE`, `created_at`)
- `complaints` (`complaint_id`, `user_id`, `title`, `description`, `category`, `location`, `ward_office`, `priority`, `status`, `created_at`, `updated_at`)
- `complaint_assignments` (`assignment_id`, `complaint_id`, `officer_id`, `department_id`, `assigned_at`, `assignment_status`)
- `complaint_status_history` (`history_id`, `complaint_id`, `changed_by`, `old_status`, `new_status`, `remarks`, `changed_at`)
- `complaint_comments` (`comment_id`, `complaint_id`, `user_id`, `comment_text`, `created_at`)
- `complaint_images` (`image_id`, `complaint_id`, `image_path`, `uploaded_at`)
- `ai_priority_assessments` (`assessment_id`, `complaint_id`, `priority_score`, `predicted_priority`, `ai_recommendation`, `assessed_at`)
- `departments` (`department_id`, `department_name`, `description`, `contact_email`, `created_at`)
- `feedback` (`feedback_id`, `complaint_id`, `user_id`, `rating`, `comments`, `submitted_at`)
- `notifications` (`notification_id`, `user_id`, `complaint_id`, `message`, `is_read`, `created_at`)

---

## Setup & Installation (Windows)

### 1. Create and Activate Virtual Environment

```powershell
py -m venv venv
.\venv\Scripts\activate
python -m pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env` and set your MySQL and Flask values:

```env
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=YOUR_MYSQL_PASSWORD
DB_NAME=civicresolve_db
SECRET_KEY=REPLACE_WITH_A_LONG_RANDOM_SECRET
COOKIE_SECURE=false
```

### 3. Prepare MySQL Database

Ensure `civicresolve_db` is created with the 10-table schema (including `add_complaint_ward_office.sql` if upgrading an older schema). If no Admin exists yet, create one locally with:

```powershell
python create_user.py
```

### 4. Run the Application

```powershell
python app.py
```

Open in your browser: **http://127.0.0.1:5000/**

> Always access the app through the Flask server (`http://127.0.0.1:5000/`) rather than opening `.html` files directly via `file:///`, so session cookies and role guards work properly.

---

## AI Model Training & Evaluation

- **Train & export model**:
  ```powershell
  python train_model.py
  ```
- **Evaluate 80/20 stratified holdout (`220` test records)**:
  ```powershell
  python test_model.py
  ```
- Standalone Random Forest holdout metrics recorded in `evaluation_report.json`:
  - **Overall Accuracy**: `64.55%`
  - **Critical F1-Score**: `0.93` (Precision `0.97`, Recall `0.88`)
  - **High F1-Score**: `0.76`
  - At runtime, `ai_priority.py` combines domain hazard rules with `priority_model.joblib` so critical civic hazards are elevated reliably.

---

## API Endpoints Summary

| Group | Method & Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| **System** | `GET /api/health`, `GET /api/db-test` | Public | API and MySQL health checks |
| **Metadata** | `GET /api/wards`, `GET /api/areas` | Public | 15 PMC wards and 54 Pune localities |
| **Auth** | `POST /api/login`, `POST /api/logout`, `GET /api/me` | Public / Auth | Unified role-detecting login, logout, session info |
| **Auth** | `POST /api/register`, `POST /api/forgot-password` | Public | Citizen-only registration & password reset |
| **Complaints** | `POST /api/complaints` | Citizen | Submit complaint + image + AI priority assessment |
| **Complaints** | `GET /api/complaints`, `GET /api/complaints/<id>` | Auth (Scoped) | Role- & ward-scoped complaint list and details |
| **Complaints** | `POST /api/complaints/<id>/assign`, `PUT /api/complaints/<id>/status` | Officer / Admin | Same-ward officer assignment & status/priority updates |
| **Complaints** | `POST/GET /api/complaints/<id>/comments`, `POST /api/complaints/<id>/feedback` | Auth / Citizen | Complaint comments and resolution rating |
| **Admin** | `GET/POST /api/admin/users`, `PUT /api/admin/users/<id>` | Admin | Manage officers and user details |
| **Admin** | `GET /api/admin/officers`, `PUT /api/admin/officers/<id>/ward`, `GET /api/admin/ward-stats` | Admin | Officer directory, ward reassignment, 15-ward stats |
| **Analytics** | `GET /api/analytics`, `GET /api/notifications` | Officer / Admin / Auth | Ward-scoped or city-wide analytics and notifications |
