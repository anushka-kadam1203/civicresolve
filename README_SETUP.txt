CIVICRESOLVE - UPDATED PROJECT SETUP (WINDOWS)
==============================================

IMPORTANT
---------
This updated copy keeps the original HTML pages, Flask backend, MySQL schema
expectations, and AI priority module. It excludes the bundled venv and the
uploaded .env file so local dependencies and database passwords are not copied.

1. OPEN THE PROJECT
-------------------
Extract this ZIP to a folder, for example:
C:\DBMS-CP\CivicResolve_completed

Open that folder in VS Code. Do not open an individual HTML file directly.
The pages must be served by Flask so browser sessions work correctly.

2. SET UP THE ENVIRONMENT
-------------------------
Open the VS Code terminal in the project folder and run:

    py -m venv venv
    venv\Scripts\activate
    python -m pip install -r requirements.txt

3. CONFIGURE MYSQL
------------------
Create/use the MySQL database civicresolve_db and your existing 10-table schema.
Copy .env.example to a new file named .env, then enter your own MySQL values:

    DB_HOST=localhost
    DB_USER=root
    DB_PASSWORD=your_actual_mysql_password
    DB_NAME=civicresolve_db
    SECRET_KEY=a_long_random_secret_value
    COOKIE_SECURE=false

If you already have a working .env in your original project folder, keep it and
add SECRET_KEY and COOKIE_SECURE. Do not overwrite your working credentials.

4. START THE APPLICATION
------------------------
With the virtual environment activated:

    python app.py

Open this URL in your browser:

    http://127.0.0.1:5000/

Do not use file:///.../index.html. Login uses a Flask session cookie.

5. LOGIN AND REGISTRATION
-------------------------
- Public registration creates citizen accounts only.
- A successful registration signs the citizen in automatically.
- Login verifies the account email and password and redirects by database role.
- Citizen accounts go to citizen.html.
- Officer/admin accounts go to officer.html.
- Analytics is available to officer/admin accounts.
- Use the Log out icon in the dashboard header to end the session.

6. CREATE AN OFFICER OR ADMIN ACCOUNT
-------------------------------------
Public registration cannot create privileged accounts. Create the first admin
or an officer from the terminal (this script prompts for credentials and does
not put the password in a command or source file):

    python create_user.py

Choose admin or officer when prompted. This inserts a password hash into users.
After creating an admin, the existing /api/admin/users endpoint can create
additional privileged users, subject to the database schema.

7. QUICK API CHECKS
-------------------
Open these URLs while Flask is running:

    http://127.0.0.1:5000/api/health
    http://127.0.0.1:5000/api/db-test

/api/db-test should report civicresolve_db. If it fails, check MySQL is running,
the database exists, and the .env credentials are correct.

AUTHENTICATION CHANGES IN THIS COPY
-----------------------------------
- Server-side page access checks for citizen/officer/admin pages.
- Login and registration start a clean Flask session.
- Sessions are HTTP-only, SameSite=Lax, and expire after 8 hours.
- Logout clears the Flask session; dashboard pages are marked no-store.
- Protected APIs require a session and role where appropriate.
- Complaint creation uses the signed-in citizen ID, not a caller-supplied ID.
- Citizens cannot request another citizen's complaint list/details.
- Notification read updates are scoped to the signed-in user.
- Dashboard headers include a logout control.

TESTING LIMITATION
------------------
The Python files and frontend JavaScript were syntax-checked. Registration, login,
logout, session checks, dashboard access guards, and role denial were exercised
with a mocked database. A live MySQL integration test was not possible here. Test against your local civicresolve_db
before presenting. If an error appears, share the exact terminal traceback and
browser Network response (hide passwords and secret keys).

TRAINED AI PRIORITY MODEL
------------------------
This copy includes priority_model.joblib, a TF-IDF + Random Forest pipeline
trained on 1,100 supplied municipal complaint examples. The Flask complaint
creation API calls this model through ai_priority.py when the model and
scikit-learn/joblib dependencies load successfully. If loading or prediction
fails, the original rule-based priority logic is used as a fallback.

Install the full requirements after activating the virtual environment:

    python -m pip install -r requirements.txt

The model uses complaint category/title/description text. It deliberately
does not use the location field because the training data is not Pune-specific.
The held-out test accuracy was 66.36% on 220 examples. Low-priority recall was
31.7%, so officers should review AI predictions rather than treating them as
final decisions. The dataset's source and license were not independently
verified; check Kaggle's license/terms before public redistribution or use.
This model has not been validated on real Pune complaint data.

PMC ADMINISTRATIVE WARD OFFICE REGISTRATION
------------------------------------------
The citizen registration form now includes the 15 Pune Municipal Corporation
administrative ward offices (these are not the 41 electoral Prabhags).

Before running the updated registration flow, open MySQL Workbench, select
civicresolve_db, open add_pmc_ward_office.sql, and execute it ONCE. It adds
users.ward_office. Existing users are not automatically assigned a ward; their
ward_office value remains NULL until updated. New registrations must select
one of the 15 offices and the selected value is saved in MySQL.

Ward-office list is based on the PMC administrative ward-office list snapshot
published by OpenCity/Bharatlas (2025/26). Confirm boundary/jurisdiction details
with PMC before using this for official complaint routing.
