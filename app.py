import os
import re
import datetime
import secrets
from functools import wraps
from flask import Flask, request, jsonify, session, send_from_directory, redirect
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

import db
from ai_priority import assess_complaint_priority

load_dotenv()

app = Flask(__name__, static_folder=".", static_url_path="")
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE", "false").lower() == "true"
app.config["PERMANENT_SESSION_LIFETIME"] = datetime.timedelta(hours=8)
app.config["SESSION_REFRESH_EACH_REQUEST"] = True
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB max

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

# Pune localities covered by the CivicResolve demonstration (PMC city and merged areas).
PUNE_AREAS = ['Aundh', 'Baner', 'Balewadi', 'Pashan', 'Sus', 'Mahalunge', 'Bavdhan', 'Kothrud', 'Karve Nagar', 'Warje', 'Shivajinagar', 'Deccan Gymkhana', 'Model Colony', 'FC Road', 'JM Road', 'Camp', 'Koregaon Park', 'Kalyani Nagar', 'Viman Nagar', 'Yerawada', 'Vishrantwadi', 'Dhanori', 'Lohegaon', 'Wadgaon Sheri', 'Kharadi', 'Mundhwa', 'Hadapsar', 'Magarpatta', 'Wanowrie', 'Salunke Vihar', 'Kondhwa', 'Undri', 'NIBM Road', 'Bibwewadi', 'Dhankawadi', 'Katraj', 'Ambegaon', 'Sinhagad Road', 'Dhayari', 'Narhe', 'Fursungi', 'Manjari', 'Wagholi', 'Vadgaon Budruk', 'Sahakar Nagar', 'Gultekdi', 'Swargate', 'Kasba Peth', 'Rasta Peth', 'Shukrawar Peth', 'Sadashiv Peth', 'Narayan Peth', 'Bhavani Peth', 'Ghorpade Peth']

# PMC administrative ward offices (15), not the 41 electoral Prabhags.
PMC_WARD_OFFICES = [
    'Yerawada Vadgaonsheri',
    'Dhole Patil Road',
    'Nagar Road Wagholi',
    'Kothrud Bawdhan',
    'Aundh Baner',
    'Ch. Shivajinagar Ghole Road',
    'Dhankawadi Katraj Ambegaon',
    'Warje Karvenagar',
    'Sinhgad Road',
    'Hadapsar Manjari',
    'Wanawadi',
    'Kondhwa Undri',
    'Bibwewadi',
    'VishramBagwada',
    'Kasaba Peth',
]

# Mapping from the 54 Pune localities to the 15 PMC administrative ward offices.
AREA_TO_WARD = {
    'Yerawada': 'Yerawada Vadgaonsheri',
    'Vishrantwadi': 'Yerawada Vadgaonsheri',
    'Dhanori': 'Yerawada Vadgaonsheri',
    'Lohegaon': 'Yerawada Vadgaonsheri',
    'Wadgaon Sheri': 'Yerawada Vadgaonsheri',
    'Kalyani Nagar': 'Yerawada Vadgaonsheri',
    'Koregaon Park': 'Dhole Patil Road',
    'Camp': 'Dhole Patil Road',
    'Mundhwa': 'Dhole Patil Road',
    'Viman Nagar': 'Nagar Road Wagholi',
    'Kharadi': 'Nagar Road Wagholi',
    'Wagholi': 'Nagar Road Wagholi',
    'Kothrud': 'Kothrud Bawdhan',
    'Bavdhan': 'Kothrud Bawdhan',
    'Aundh': 'Aundh Baner',
    'Baner': 'Aundh Baner',
    'Balewadi': 'Aundh Baner',
    'Pashan': 'Aundh Baner',
    'Sus': 'Aundh Baner',
    'Mahalunge': 'Aundh Baner',
    'Shivajinagar': 'Ch. Shivajinagar Ghole Road',
    'Deccan Gymkhana': 'Ch. Shivajinagar Ghole Road',
    'Model Colony': 'Ch. Shivajinagar Ghole Road',
    'FC Road': 'Ch. Shivajinagar Ghole Road',
    'JM Road': 'Ch. Shivajinagar Ghole Road',
    'Dhankawadi': 'Dhankawadi Katraj Ambegaon',
    'Katraj': 'Dhankawadi Katraj Ambegaon',
    'Ambegaon': 'Dhankawadi Katraj Ambegaon',
    'Warje': 'Warje Karvenagar',
    'Karve Nagar': 'Warje Karvenagar',
    'Sinhagad Road': 'Sinhgad Road',
    'Dhayari': 'Sinhgad Road',
    'Narhe': 'Sinhgad Road',
    'Vadgaon Budruk': 'Sinhgad Road',
    'Hadapsar': 'Hadapsar Manjari',
    'Magarpatta': 'Hadapsar Manjari',
    'Fursungi': 'Hadapsar Manjari',
    'Manjari': 'Hadapsar Manjari',
    'Wanowrie': 'Wanawadi',
    'Salunke Vihar': 'Wanawadi',
    'Kondhwa': 'Kondhwa Undri',
    'Undri': 'Kondhwa Undri',
    'NIBM Road': 'Kondhwa Undri',
    'Bibwewadi': 'Bibwewadi',
    'Sahakar Nagar': 'Bibwewadi',
    'Gultekdi': 'Bibwewadi',
    'Sadashiv Peth': 'VishramBagwada',
    'Narayan Peth': 'VishramBagwada',
    'Shukrawar Peth': 'VishramBagwada',
    'Swargate': 'VishramBagwada',
    'Kasba Peth': 'Kasaba Peth',
    'Rasta Peth': 'Kasaba Peth',
    'Bhavani Peth': 'Kasaba Peth',
    'Ghorpade Peth': 'Kasaba Peth',
}


def resolve_ward_office(area=None, location=None, explicit_ward=None, fallback_ward=None):
    """Resolve a complaint's PMC administrative ward office from explicit ward, Pune area, or location string."""
    if explicit_ward and explicit_ward in PMC_WARD_OFFICES:
        return explicit_ward
    if area:
        area_clean = area.strip()
        if area_clean in AREA_TO_WARD:
            return AREA_TO_WARD[area_clean]
        if area_clean in PMC_WARD_OFFICES:
            return area_clean
    if location:
        loc = location.strip()
        m = re.match(r"^Ward\s*(\d+)\b", loc, re.IGNORECASE)
        if m:
            idx = int(m.group(1))
            if 1 <= idx <= len(PMC_WARD_OFFICES):
                return PMC_WARD_OFFICES[idx - 1]
        loc_lower = loc.lower()
        for ward in PMC_WARD_OFFICES:
            if ward.lower() in loc_lower:
                return ward
        for area_key in sorted(AREA_TO_WARD.keys(), key=len, reverse=True):
            if area_key.lower() in loc_lower:
                return AREA_TO_WARD[area_key]
    if fallback_ward and fallback_ward in PMC_WARD_OFFICES:
        return fallback_ward
    return None


# -------------------------------------------------------------
# Database Utility Functions
# -------------------------------------------------------------
def get_cursor():
    conn = db.get_db_connection()
    cursor = conn.cursor(dictionary=True)
    return conn, cursor

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def get_user_role_and_ward(cursor, user_id):
    """Fetch the live role and ward_office from MySQL so ward reassignments take effect immediately."""
    cursor.execute("SELECT role, ward_office FROM users WHERE user_id = %s", (user_id,))
    row = cursor.fetchone()
    if not row:
        return None, None
    return row.get("role"), row.get("ward_office")

def authorize_complaint_access(cursor, complaint_id, user_id, session_role):
    """
    Enforce strict role-based and ward-based access control on a single complaint.
    Returns (complaint_dict, None) on success, or (None, (json_response, status_code)) on denial.
    """
    cursor.execute(
        """SELECT c.*, u.full_name AS citizen_name, u.email AS citizen_email
           FROM complaints c
           LEFT JOIN users u ON c.user_id = u.user_id
           WHERE c.complaint_id = %s""",
        (complaint_id,)
    )
    complaint = cursor.fetchone()
    if not complaint:
        return None, (jsonify({"status": "error", "message": "Complaint not found"}), 404)

    live_role, live_ward = get_user_role_and_ward(cursor, user_id)
    if not live_role:
        return None, (jsonify({"status": "error", "message": "Account not found. Please log in again."}), 401)
    effective_role = live_role

    if effective_role == "citizen":
        if complaint.get("user_id") != user_id:
            return None, (jsonify({
                "status": "error",
                "message": "You can only access your own complaints."
            }), 403)
    elif effective_role == "officer":
        if not live_ward:
            return None, (jsonify({
                "status": "error",
                "message": "No ward assigned to your officer account. Contact Municipal Admin."
            }), 403)
        if complaint.get("ward_office") != live_ward:
            return None, (jsonify({
                "status": "error",
                "message": f"Access denied. Complaint belongs to '{complaint.get('ward_office')}', outside your assigned ward '{live_ward}'."
            }), 403)
    elif effective_role != "admin":
        return None, (jsonify({"status": "error", "message": "Access denied."}), 403)

    return complaint, None

# -------------------------------------------------------------
# Role-Based Access Control (RBAC) Decorators
# -------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({
                "status": "error",
                "message": "Authentication required. Please log in."
            }), 401
        return f(*args, **kwargs)
    return decorated_function

def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "user_id" not in session:
                return jsonify({
                    "status": "error",
                    "message": "Authentication required. Please log in."
                }), 401
            user_role = session.get("role")
            if user_role not in allowed_roles:
                return jsonify({
                    "status": "error",
                    "message": f"Access denied. Requires one of roles: {list(allowed_roles)}"
                }), 403
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# -------------------------------------------------------------
# Static HTML Page Serving
# -------------------------------------------------------------
def _dashboard_for_role(role):
    if role == "admin":
        return "/admin"
    if role == "officer":
        return "/officer"
    if role == "citizen":
        return "/citizen"
    return "/login"

@app.route("/")
@app.route("/login")
@app.route("/index.html")
def serve_index():
    # If already signed in, send the user directly to their role-specific dashboard.
    role = session.get("role")
    if role in ("citizen", "officer", "admin"):
        return redirect(_dashboard_for_role(role))
    response = send_from_directory(".", "index.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.route("/citizen")
@app.route("/citizen.html")
def serve_citizen():
    role = session.get("role")
    if role in ("officer", "admin"):
        return redirect(_dashboard_for_role(role))
    if role != "citizen":
        return redirect("/login")
    response = send_from_directory(".", "citizen.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.route("/officer")
@app.route("/officer.html")
def serve_officer():
    role = session.get("role")
    if role in ("admin", "citizen"):
        return redirect(_dashboard_for_role(role))
    if role != "officer":
        return redirect("/login")
    response = send_from_directory(".", "officer.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.route("/admin")
@app.route("/admin.html")
def serve_admin():
    role = session.get("role")
    if role in ("officer", "citizen"):
        return redirect(_dashboard_for_role(role))
    if role != "admin":
        return redirect("/login")
    response = send_from_directory(".", "admin.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.route("/analytics")
@app.route("/analytics.html")
def serve_analytics():
    role = session.get("role")
    if role == "citizen":
        return redirect("/citizen")
    if role not in ("officer", "admin"):
        return redirect("/login")
    response = send_from_directory(".", "analytics.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.route("/uploads/<path:filename>")
@login_required
def serve_upload(filename):
    image_url = f"/uploads/{filename}"
    try:
        conn, cursor = get_cursor()
        cursor.execute(
            "SELECT complaint_id FROM complaint_images WHERE image_path = %s ORDER BY image_id DESC LIMIT 1",
            (image_url,)
        )
        row = cursor.fetchone()
        if row and row.get("complaint_id"):
            _, auth_err = authorize_complaint_access(
                cursor, row["complaint_id"], session.get("user_id"), session.get("role")
            )
            if auth_err:
                cursor.close()
                conn.close()
                return auth_err
        cursor.close()
        conn.close()
    except Exception:
        return jsonify({"status": "error", "message": "Unable to verify file access"}), 500
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

# -------------------------------------------------------------
# System Health & Test Routes
# -------------------------------------------------------------
@app.route("/api/health")
def health():
    return jsonify({
        "status": "success",
        "message": "CivicResolve API is working"
    })

@app.route("/api/areas", methods=["GET"])
def get_pune_areas():
    """Return the Pune localities available in the complaint form."""
    return jsonify({"status": "success", "city": "Pune", "areas": PUNE_AREAS}), 200

@app.route("/api/wards", methods=["GET"])
def get_pmc_wards():
    """Return all 15 PMC administrative ward offices and Pune area mappings."""
    return jsonify({
        "status": "success",
        "city": "Pune",
        "wards": PMC_WARD_OFFICES,
        "areas": PUNE_AREAS,
        "area_to_ward": AREA_TO_WARD
    }), 200


@app.route("/api/db-test")
def database_test():
    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT DATABASE()")
        database = cursor.fetchone()
        cursor.close()
        conn.close()
        return jsonify({
            "status": "success",
            "database": list(database.values())[0] if database else None,
            "message": "MySQL connected successfully"
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Database connection failed: {str(e)}"
        }), 500

# -------------------------------------------------------------
# PRIORITY 1: Authentication & User Management APIs
# -------------------------------------------------------------
@app.route("/api/register", methods=["POST"])
def register():
    session.clear()
    data = request.get_json(silent=True) or request.form.to_dict()
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    ward_office = (data.get("ward_office") or "").strip()
    requested_role = (data.get("role") or "").strip().lower()

    if requested_role and requested_role != "citizen":
        return jsonify({
            "status": "error",
            "message": "Public registration is restricted to Citizens only. Officer accounts are created by the Municipal Admin."
        }), 403

    if not full_name:
        return jsonify({"status": "error", "message": "Full legal name is required."}), 400
    if not email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify({"status": "error", "message": "Please enter a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"status": "error", "message": "Password must be at least 8 characters long."}), 400

    role = "citizen"
    if ward_office not in PMC_WARD_OFFICES:
        return jsonify({"status": "error", "message": "Please select a valid Pune Municipal Corporation ward office."}), 400

    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "An account with this email already exists. Please sign in instead."}), 409

        pw_hash = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (full_name, email, password_hash, role, ward_office) VALUES (%s, %s, %s, %s, %s)",
            (full_name, email, pw_hash, role, ward_office)
        )
        conn.commit()
        new_user_id = cursor.lastrowid
        cursor.close()
        conn.close()

        # Start a clean session after successful citizen registration.
        session.clear()
        session.permanent = True
        session["user_id"] = new_user_id
        session["role"] = role
        session["email"] = email
        session["full_name"] = full_name
        session["ward_office"] = ward_office

        return jsonify({
            "status": "success",
            "message": "Citizen account registered successfully.",
            "redirect_url": "/citizen",
            "user": {
                "user_id": new_user_id,
                "full_name": full_name,
                "email": email,
                "role": role,
                "ward_office": ward_office
            }
        }), 201

    except Exception as e:
        return jsonify({"status": "error", "message": f"Registration failed: {str(e)}"}), 500

@app.route("/api/login", methods=["POST"])
def login():
    session.clear()
    data = request.get_json(silent=True) or request.form.to_dict()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email:
        return jsonify({"status": "error", "message": "Email address is required."}), 400
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify({"status": "error", "message": "Please enter a valid email address."}), 400
    if not password:
        return jsonify({"status": "error", "message": "Password is required."}), 400

    try:
        conn, cursor = get_cursor()
        cursor.execute(
            "SELECT user_id, full_name, email, password_hash, role, ward_office FROM users WHERE email = %s",
            (email,)
        )
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if not user:
            return jsonify({"status": "error", "message": "Account not found. No account exists with this email address."}), 404

        # Verify modern password hashes. Upgrade a legacy plain-text value only
        # after a successful match, so it is not kept in the database.
        stored_hash = user["password_hash"] or ""
        valid_password = False
        if stored_hash.startswith(("pbkdf2:", "scrypt:")):
            valid_password = check_password_hash(stored_hash, password)
        elif stored_hash == password and password:
            valid_password = True
            upgraded_hash = generate_password_hash(password)
            conn2, cursor2 = get_cursor()
            cursor2.execute("UPDATE users SET password_hash = %s WHERE user_id = %s", (upgraded_hash, user["user_id"]))
            conn2.commit()
            cursor2.close()
            conn2.close()

        if not valid_password:
            return jsonify({"status": "error", "message": "Incorrect password. Please check your password and try again."}), 401

        # Start a new session to avoid retaining any pre-login session values.
        session.clear()
        session.permanent = True
        session["user_id"] = user["user_id"]
        session["role"] = user["role"]
        session["email"] = user["email"]
        session["full_name"] = user["full_name"]
        session["ward_office"] = user.get("ward_office")

        return jsonify({
            "status": "success",
            "message": "Login successful",
            "redirect_url": _dashboard_for_role(user["role"]),
            "user": {
                "user_id": user["user_id"],
                "full_name": user["full_name"],
                "email": user["email"],
                "role": user["role"],
                "ward_office": user.get("ward_office")
            }
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Login failed: {str(e)}"}), 500


@app.route("/api/forgot-password", methods=["POST"])
def forgot_password():
    """Allows a user to reset their password using their registered email and full name or direct new password."""
    data = request.get_json(silent=True) or request.form.to_dict()
    email = (data.get("email") or "").strip().lower()
    new_password = (data.get("new_password") or "").strip()

    if not email or not new_password:
        return jsonify({"status": "error", "message": "Email and new password are required"}), 400

    if len(new_password) < 8:
        return jsonify({"status": "error", "message": "Password must be at least 8 characters long"}), 400

    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id, full_name, email FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()

        if not user:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "No account found with this email address"}), 404

        new_hash = generate_password_hash(new_password)
        cursor.execute("UPDATE users SET password_hash = %s WHERE user_id = %s", (new_hash, user["user_id"]))
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": f"Password reset successfully for {email}. You can now sign in with your new password."
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Password reset failed: {str(e)}"}), 500

@app.route("/api/me", methods=["GET"])
def get_current_user():
    if "user_id" in session:
        user_id = session.get("user_id")
        try:
            conn, cursor = get_cursor()
            cursor.execute(
                "SELECT user_id, full_name, email, role, ward_office, created_at FROM users WHERE user_id = %s",
                (user_id,)
            )
            db_user = cursor.fetchone()
            cursor.close()
            conn.close()
            if db_user:
                if db_user.get("created_at") and isinstance(db_user["created_at"], (datetime.date, datetime.datetime)):
                    db_user["created_at"] = db_user["created_at"].isoformat()
                session["role"] = db_user["role"]
                session["full_name"] = db_user["full_name"]
                session["email"] = db_user["email"]
                session["ward_office"] = db_user.get("ward_office")
                return jsonify({
                    "status": "success",
                    "authenticated": True,
                    "user": db_user
                }), 200
        except Exception:
            pass
        return jsonify({
            "status": "success",
            "authenticated": True,
            "user": {
                "user_id": session.get("user_id"),
                "full_name": session.get("full_name"),
                "email": session.get("email"),
                "role": session.get("role"),
                "ward_office": session.get("ward_office")
            }
        }), 200
    return jsonify({
        "status": "success",
        "authenticated": False,
        "user": None
    }), 200

@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({
        "status": "success",
        "message": "Logged out successfully"
    }), 200

# -------------------------------------------------------------
# PRIORITY 2: Complaint Management & AI Priority Integration
# -------------------------------------------------------------
@app.route("/api/departments", methods=["GET"])
@login_required
def list_departments():
    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT department_id, department_name, description, contact_email FROM departments ORDER BY department_name")
        departments = cursor.fetchall()
        cursor.close()
        conn.close()
        return jsonify(departments), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/complaints", methods=["POST"])
@role_required("citizen")
def create_complaint():
    # Support both JSON payload and multipart form-data (with file upload)
    if request.is_json:
        data = request.get_json()
    else:
        data = request.form.to_dict()

    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip()
    category = (data.get("category") or "").strip()
    area = (data.get("area") or "").strip()
    street_address = (data.get("address") or "").strip()
    explicit_ward = (data.get("ward_office") or "").strip()
    # New form submissions use a verified Pune locality. The location fallback
    # keeps older API clients/Postman requests backward-compatible.
    if area:
        if area not in PUNE_AREAS:
            return jsonify({"status": "error", "message": "Please select a valid Pune area."}), 400
        location = f"{area} - {street_address}".strip(" -")
    else:
        location = (data.get("location") or "").strip()

    if explicit_ward and explicit_ward not in PMC_WARD_OFFICES:
        return jsonify({"status": "error", "message": "Please select a valid PMC ward office."}), 400

    if not title or not description or not category or not location:
        return jsonify({
            "status": "error",
            "message": "Title, description, category, Pune area, and street/landmark are required."
        }), 400

    # The authenticated citizen's session is the only trusted identity source.
    user_id = session.get("user_id")

    try:
        conn, cursor = get_cursor()

        # Confirm the session user still exists before creating a complaint.
        cursor.execute("SELECT user_id, ward_office FROM users WHERE user_id = %s AND role = 'citizen'", (user_id,))
        user_row = cursor.fetchone()
        if not user_row:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Citizen account not found. Please log in again."}), 401

        ward_office = resolve_ward_office(
            area=area,
            location=location,
            explicit_ward=explicit_ward,
            fallback_ward=user_row.get("ward_office") or PMC_WARD_OFFICES[0]
        )

        # Execute AI Priority Assessment Module
        ai_res = assess_complaint_priority(title, description, category, location)
        predicted_priority = ai_res["predicted_priority"]
        priority_score = ai_res["priority_score"]
        ai_recommendation = ai_res["ai_recommendation"]

        # Insert complaint into MySQL
        cursor.execute(
            """INSERT INTO complaints (user_id, title, description, category, location, ward_office, priority, status)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 'Submitted')""",
            (user_id, title, description, category, location, ward_office, predicted_priority)
        )
        complaint_id = cursor.lastrowid

        # Insert AI Assessment record
        cursor.execute(
            """INSERT INTO ai_priority_assessments (complaint_id, priority_score, predicted_priority, ai_recommendation)
               VALUES (%s, %s, %s, %s)""",
            (complaint_id, priority_score, predicted_priority, ai_recommendation)
        )
        assessment_id = cursor.lastrowid

        # Record initial status in complaint_status_history
        cursor.execute(
            """INSERT INTO complaint_status_history (complaint_id, changed_by, old_status, new_status, remarks)
               VALUES (%s, %s, NULL, 'Submitted', %s)""",
            (complaint_id, user_id, f"Complaint filed by citizen in ward '{ward_office}'. AI assessed priority as {predicted_priority} (Score: {priority_score}).")
        )

        # Handle Image Upload if provided
        uploaded_image_path = None
        if "image" in request.files:
            file = request.files["image"]
            if file and file.filename and allowed_file(file.filename):
                fname = secure_filename(file.filename)
                unique_name = f"c{complaint_id}_{int(datetime.datetime.now().timestamp())}_{fname}"
                file_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
                file.save(file_path)
                uploaded_image_path = f"/uploads/{unique_name}"
                cursor.execute(
                    "INSERT INTO complaint_images (complaint_id, image_path) VALUES (%s, %s)",
                    (complaint_id, uploaded_image_path)
                )

        # Create confirmation notification for citizen
        cursor.execute(
            """INSERT INTO notifications (user_id, complaint_id, message)
               VALUES (%s, %s, %s)""",
            (user_id, complaint_id, f"Complaint #{complaint_id} '{title}' ({ward_office}) submitted successfully. Triage Priority: {predicted_priority}.")
        )

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": "Complaint submitted successfully and assessed by AI",
            "complaint_id": complaint_id,
            "complaint": {
                "complaint_id": complaint_id,
                "user_id": user_id,
                "title": title,
                "description": description,
                "category": category,
                "location": location,
                "ward_office": ward_office,
                "priority": predicted_priority,
                "status": "Submitted",
                "image_path": uploaded_image_path
            },
            "ai_assessment": {
                "assessment_id": assessment_id,
                "priority_score": priority_score,
                "predicted_priority": predicted_priority,
                "ai_recommendation": ai_recommendation,
                "suggested_department": ai_res.get("suggested_department")
            }
        }), 201

    except Exception as e:
        return jsonify({"status": "error", "message": f"Failed to submit complaint: {str(e)}"}), 500

@app.route("/api/complaints", methods=["GET"])
@login_required
def list_complaints():
    # Filter parameters
    status_filter = request.args.get("status")
    priority_filter = request.args.get("priority")
    category_filter = request.args.get("category")
    ward_filter = (request.args.get("ward") or request.args.get("ward_office") or "").strip()
    officer_filter = request.args.get("officer_id")
    search_query = request.args.get("search")
    user_id_param = request.args.get("user_id")

    current_user_id = session.get("user_id")
    session_role = session.get("role")

    try:
        conn, cursor = get_cursor()
        live_role, live_ward = get_user_role_and_ward(cursor, current_user_id)
        if not live_role:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Account not found. Please log in again."}), 401
        effective_role = live_role

        where_clauses = []
        params = []

        if effective_role == "citizen":
            where_clauses.append("c.user_id = %s")
            params.append(current_user_id)
        elif effective_role == "officer":
            if not live_ward:
                cursor.close()
                conn.close()
                return jsonify({
                    "status": "success",
                    "assigned_ward": None,
                    "count": 0,
                    "complaints": [],
                    "message": "No ward assigned to your officer account. Contact Municipal Admin."
                }), 200
            if ward_filter and ward_filter.lower() != "all" and ward_filter != live_ward:
                cursor.close()
                conn.close()
                return jsonify({
                    "status": "error",
                    "message": f"Access denied. You can only view complaints in your assigned ward '{live_ward}'."
                }), 403
            where_clauses.append("c.ward_office = %s")
            params.append(live_ward)
        elif effective_role == "admin":
            if user_id_param:
                try:
                    uid_val = int(user_id_param)
                except (TypeError, ValueError):
                    cursor.close()
                    conn.close()
                    return jsonify({"status": "error", "message": "Invalid user_id filter"}), 400
                where_clauses.append("c.user_id = %s")
                params.append(uid_val)
            if ward_filter and ward_filter.lower() != "all":
                where_clauses.append("c.ward_office = %s")
                params.append(ward_filter)
            if officer_filter:
                try:
                    oid_val = int(officer_filter)
                except (TypeError, ValueError):
                    cursor.close()
                    conn.close()
                    return jsonify({"status": "error", "message": "Invalid officer_id filter"}), 400
                where_clauses.append("ca.officer_id = %s")
                params.append(oid_val)
        else:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Access denied."}), 403

        if status_filter and status_filter.lower() != "all":
            where_clauses.append("c.status = %s")
            params.append(status_filter)

        if priority_filter and priority_filter.lower() != "all":
            where_clauses.append("c.priority = %s")
            params.append(priority_filter)

        if category_filter and category_filter.lower() != "all":
            where_clauses.append("c.category = %s")
            params.append(category_filter)

        if search_query:
            where_clauses.append("(c.title LIKE %s OR c.description LIKE %s OR c.location LIKE %s OR c.ward_office LIKE %s OR CAST(c.complaint_id AS CHAR) LIKE %s)")
            q = f"%{search_query}%"
            params.extend([q, q, q, q, q])

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        query = f"""
            SELECT 
                c.complaint_id, c.user_id, c.title, c.description, c.category, c.location, c.ward_office,
                c.priority, c.status, c.created_at, c.updated_at,
                u.full_name AS citizen_name, u.email AS citizen_email,
                ai.priority_score, ai.predicted_priority, ai.ai_recommendation,
                ca.assignment_id, ca.officer_id, off_u.full_name AS assigned_officer_name,
                off_u.ward_office AS assigned_officer_ward,
                d.department_name AS assigned_department_name,
                (SELECT image_path FROM complaint_images WHERE complaint_id = c.complaint_id ORDER BY image_id DESC LIMIT 1) AS image_path
            FROM complaints c
            LEFT JOIN users u ON c.user_id = u.user_id
            LEFT JOIN ai_priority_assessments ai ON ai.assessment_id = (
                SELECT MAX(ai2.assessment_id) FROM ai_priority_assessments ai2 WHERE ai2.complaint_id = c.complaint_id
            )
            LEFT JOIN complaint_assignments ca ON ca.assignment_id = (
                SELECT MAX(ca2.assignment_id) FROM complaint_assignments ca2 WHERE ca2.complaint_id = c.complaint_id
            )
            LEFT JOIN users off_u ON ca.officer_id = off_u.user_id
            LEFT JOIN departments d ON ca.department_id = d.department_id
            {where_sql}
            ORDER BY 
                CASE c.priority 
                    WHEN 'Critical' THEN 1 
                    WHEN 'High' THEN 2 
                    WHEN 'Medium' THEN 3 
                    WHEN 'Low' THEN 4 
                    ELSE 5 
                END,
                c.created_at DESC
        """

        cursor.execute(query, tuple(params))
        complaints = cursor.fetchall()
        cursor.close()
        conn.close()

        # Format dates to ISO strings for JSON serialization
        for item in complaints:
            if item.get("created_at") and isinstance(item["created_at"], (datetime.date, datetime.datetime)):
                item["created_at"] = item["created_at"].isoformat()
            if item.get("updated_at") and isinstance(item["updated_at"], (datetime.date, datetime.datetime)):
                item["updated_at"] = item["updated_at"].isoformat()
            if item.get("priority_score") is not None:
                item["priority_score"] = float(item["priority_score"])

        return jsonify({
            "status": "success",
            "assigned_ward": live_ward if effective_role == "officer" else None,
            "count": len(complaints),
            "complaints": complaints
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/complaints/<int:complaint_id>", methods=["GET"])
@login_required
def get_complaint_details(complaint_id):
    try:
        conn, cursor = get_cursor()

        complaint, auth_err = authorize_complaint_access(
            cursor, complaint_id, session.get("user_id"), session.get("role")
        )
        if auth_err:
            cursor.close()
            conn.close()
            return auth_err

        # AI assessment
        cursor.execute(
            "SELECT * FROM ai_priority_assessments WHERE complaint_id = %s ORDER BY assessment_id DESC LIMIT 1",
            (complaint_id,)
        )
        ai_assessment = cursor.fetchone()

        # Current assignment
        cursor.execute(
            """SELECT ca.*, u.full_name AS officer_name, u.email AS officer_email, u.ward_office AS officer_ward, d.department_name
               FROM complaint_assignments ca
               LEFT JOIN users u ON ca.officer_id = u.user_id
               LEFT JOIN departments d ON ca.department_id = d.department_id
               WHERE ca.complaint_id = %s ORDER BY ca.assignment_id DESC LIMIT 1""",
            (complaint_id,)
        )
        assignment = cursor.fetchone()

        # Status history
        cursor.execute(
            """SELECT h.*, u.full_name AS changed_by_name, u.role AS changed_by_role
               FROM complaint_status_history h
               LEFT JOIN users u ON h.changed_by = u.user_id
               WHERE h.complaint_id = %s ORDER BY h.changed_at ASC""",
            (complaint_id,)
        )
        history = cursor.fetchall()

        # Images
        cursor.execute(
            "SELECT * FROM complaint_images WHERE complaint_id = %s ORDER BY image_id ASC",
            (complaint_id,)
        )
        images = cursor.fetchall()

        # Comments
        cursor.execute(
            """SELECT c.*, u.full_name AS user_name, u.role AS user_role
               FROM complaint_comments c
               LEFT JOIN users u ON c.user_id = u.user_id
               WHERE c.complaint_id = %s ORDER BY c.created_at ASC""",
            (complaint_id,)
        )
        comments = cursor.fetchall()

        # Feedback
        cursor.execute(
            "SELECT * FROM feedback WHERE complaint_id = %s ORDER BY feedback_id DESC LIMIT 1",
            (complaint_id,)
        )
        feedback = cursor.fetchone()

        cursor.close()
        conn.close()

        # Serialization formatting
        for item in [complaint, ai_assessment, assignment, feedback]:
            if item:
                for k, v in item.items():
                    if isinstance(v, (datetime.date, datetime.datetime)):
                        item[k] = v.isoformat()
                    elif hasattr(v, "__float__"):
                        item[k] = float(v)

        for rec in history + images + comments:
            for k, v in rec.items():
                if isinstance(v, (datetime.date, datetime.datetime)):
                    rec[k] = v.isoformat()

        return jsonify({
            "status": "success",
            "complaint": complaint,
            "ai_assessment": ai_assessment,
            "assignment": assignment,
            "history": history,
            "images": images,
            "comments": comments,
            "feedback": feedback
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/complaints/<int:complaint_id>/images", methods=["POST"])
@role_required("citizen")
def upload_complaint_image(complaint_id):
    if "image" not in request.files:
        return jsonify({"status": "error", "message": "No image file provided"}), 400

    file = request.files["image"]
    if file.filename == "" or not allowed_file(file.filename):
        return jsonify({"status": "error", "message": "Invalid file type. Allowed: png, jpg, jpeg, gif, webp"}), 400

    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id FROM complaints WHERE complaint_id = %s", (complaint_id,))
        owner = cursor.fetchone()
        if not owner:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Complaint not found"}), 404
        if owner.get("user_id") != session.get("user_id"):
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "You can only upload images to your own complaints."}), 403

        fname = secure_filename(file.filename)
        unique_name = f"c{complaint_id}_{int(datetime.datetime.now().timestamp())}_{fname}"
        file_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
        file.save(file_path)
        img_url = f"/uploads/{unique_name}"
        cursor.execute(
            "INSERT INTO complaint_images (complaint_id, image_path) VALUES (%s, %s)",
            (complaint_id, img_url)
        )
        conn.commit()
        image_id = cursor.lastrowid
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": "Image uploaded successfully",
            "image_id": image_id,
            "image_path": img_url
        }), 201

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# -------------------------------------------------------------
# PRIORITY 3: Officer Management & Status History APIs
# -------------------------------------------------------------
@app.route("/api/complaints/<int:complaint_id>/assign", methods=["POST"])
@role_required("officer", "admin")
def assign_complaint(complaint_id):
    data = request.get_json(silent=True) or request.form.to_dict()
    session_user_id = session.get("user_id")
    session_role = session.get("role")
    department_id = data.get("department_id")
    dept_name = data.get("department_name")

    try:
        conn, cursor = get_cursor()

        comp, auth_err = authorize_complaint_access(cursor, complaint_id, session_user_id, session_role)
        if auth_err:
            cursor.close()
            conn.close()
            return auth_err

        complaint_ward = comp.get("ward_office")

        # If department_name is given instead of id, resolve id
        if not department_id and dept_name:
            cursor.execute("SELECT department_id FROM departments WHERE department_name = %s", (dept_name,))
            dept_row = cursor.fetchone()
            if dept_row:
                department_id = dept_row["department_id"]

        # Default department if not found
        if not department_id:
            department_id = 1

        live_role, _ = get_user_role_and_ward(cursor, session_user_id)
        if not live_role:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Account not found. Please log in again."}), 401
        effective_role = live_role

        # Determine target officer:
        # - Admin selects an eligible officer from the complaint's ward.
        # - Officer assigns/claims within their own assigned ward.
        if effective_role == "admin":
            requested_officer_id = data.get("officer_id")
            if requested_officer_id:
                target_officer_id = int(requested_officer_id)
            else:
                # Fallback: find an eligible officer assigned to this complaint's ward if not specified
                cursor.execute(
                    "SELECT user_id FROM users WHERE role = 'officer' AND ward_office = %s ORDER BY user_id ASC LIMIT 1",
                    (complaint_ward,)
                )
                eligible_row = cursor.fetchone()
                if not eligible_row:
                    cursor.close()
                    conn.close()
                    return jsonify({
                        "status": "error",
                        "message": f"No eligible officer is currently assigned to ward '{complaint_ward}'. Assign an officer to this ward first."
                    }), 400
                target_officer_id = eligible_row["user_id"]
        else:
            target_officer_id = session_user_id

        cursor.execute(
            "SELECT user_id, full_name, ward_office FROM users WHERE user_id = %s AND role = 'officer'",
            (target_officer_id,)
        )
        target_officer = cursor.fetchone()
        if not target_officer:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "A valid officer account is required for assignment."}), 400

        if not target_officer.get("ward_office"):
            cursor.close()
            conn.close()
            return jsonify({
                "status": "error",
                "message": f"Officer '{target_officer['full_name']}' has no ward assigned and cannot be assigned complaints."
            }), 400

        if complaint_ward and target_officer.get("ward_office") != complaint_ward:
            cursor.close()
            conn.close()
            return jsonify({
                "status": "error",
                "message": f"Officer '{target_officer['full_name']}' is assigned to '{target_officer['ward_office']}' and is not eligible for ward '{complaint_ward}'."
            }), 400

        # Insert assignment record
        cursor.execute(
            """INSERT INTO complaint_assignments (complaint_id, officer_id, department_id, assignment_status)
               VALUES (%s, %s, %s, 'Assigned')""",
            (complaint_id, target_officer_id, department_id)
        )
        assignment_id = cursor.lastrowid

        # Update complaint status to 'Assigned'
        old_status = comp["status"]
        new_status = "Assigned"

        cursor.execute("UPDATE complaints SET status = %s WHERE complaint_id = %s", (new_status, complaint_id))

        # Record in complaint_status_history
        changed_by = session_user_id or target_officer_id
        remarks = data.get("remarks") or (
            f"Assigned to {target_officer['full_name']} ({target_officer['ward_office']}) - Department #{department_id}."
        )
        cursor.execute(
            """INSERT INTO complaint_status_history (complaint_id, changed_by, old_status, new_status, remarks)
               VALUES (%s, %s, %s, %s, %s)""",
            (complaint_id, changed_by, old_status, new_status, remarks)
        )

        # Notify citizen
        if comp and comp.get("user_id"):
            cursor.execute(
                """INSERT INTO notifications (user_id, complaint_id, message)
                   VALUES (%s, %s, %s)""",
                (comp["user_id"], complaint_id, f"Your complaint #{complaint_id} ({complaint_ward}) has been assigned to Officer {target_officer['full_name']} for field action.")
            )

        # Notify assigned officer (if assigned by admin or someone else)
        if target_officer_id != session_user_id:
            cursor.execute(
                """INSERT INTO notifications (user_id, complaint_id, message)
                   VALUES (%s, %s, %s)""",
                (target_officer_id, complaint_id, f"New assignment in {complaint_ward}: Complaint #{complaint_id} '{comp.get('title', '')}'.")
            )

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": f"Complaint assigned to {target_officer['full_name']} ({target_officer['ward_office']})",
            "assignment_id": assignment_id,
            "officer_id": target_officer_id,
            "officer_name": target_officer["full_name"],
            "ward_office": complaint_ward,
            "new_status": new_status
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/complaints/<int:complaint_id>/status", methods=["PUT", "POST"])
@role_required("officer", "admin")
def update_complaint_status(complaint_id):
    data = request.get_json(silent=True) or request.form.to_dict()
    new_status = data.get("status")
    new_priority = data.get("priority")
    remarks = data.get("remarks") or ""

    valid_statuses = ["Submitted", "Under Review", "Assigned", "In Progress", "Resolved", "Rejected"]
    valid_priorities = ["Low", "Medium", "High", "Critical"]

    if new_status and new_status not in valid_statuses:
        return jsonify({
            "status": "error",
            "message": f"Invalid status. Must be one of: {valid_statuses}"
        }), 400

    if new_priority:
        new_priority = new_priority.capitalize()
        if new_priority not in valid_priorities:
            return jsonify({
                "status": "error",
                "message": f"Invalid priority. Must be one of: {valid_priorities}"
            }), 400

    if not new_status and not new_priority:
        return jsonify({"status": "error", "message": "Either status or priority must be provided"}), 400

    try:
        conn, cursor = get_cursor()

        complaint, auth_err = authorize_complaint_access(
            cursor, complaint_id, session.get("user_id"), session.get("role")
        )
        if auth_err:
            cursor.close()
            conn.close()
            return auth_err

        old_status = complaint["status"]
        old_priority = complaint["priority"]
        changed_by = session.get("user_id")

        updated_status = new_status or old_status
        updated_priority = new_priority or old_priority

        # Update complaint table
        cursor.execute(
            "UPDATE complaints SET status = %s, priority = %s WHERE complaint_id = %s",
            (updated_status, updated_priority, complaint_id)
        )

        # Build informative audit remark
        log_remarks = []
        if new_status and new_status != old_status:
            log_remarks.append(f"Status changed from {old_status} to {new_status}")
        if new_priority and new_priority != old_priority:
            log_remarks.append(f"Priority updated from {old_priority} to {new_priority} by officer")
        if remarks:
            log_remarks.append(f"Note: {remarks}")
        final_remarks = "; ".join(log_remarks) if log_remarks else (remarks or "Updated by officer.")

        # Record in complaint_status_history
        cursor.execute(
            """INSERT INTO complaint_status_history (complaint_id, changed_by, old_status, new_status, remarks)
               VALUES (%s, %s, %s, %s, %s)""",
            (complaint_id, changed_by, old_status, updated_status, final_remarks)
        )

        # Notify citizen
        if complaint.get("user_id"):
            notify_msg = f"Complaint #{complaint_id} update: Status is '{updated_status}', Priority is '{updated_priority}'."
            cursor.execute(
                """INSERT INTO notifications (user_id, complaint_id, message)
                   VALUES (%s, %s, %s)""",
                (complaint["user_id"], complaint_id, notify_msg)
            )

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": f"Complaint #{complaint_id} updated successfully",
            "complaint_id": complaint_id,
            "old_status": old_status,
            "new_status": updated_status,
            "old_priority": old_priority,
            "new_priority": updated_priority,
            "remarks": final_remarks
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/officer/complaints", methods=["GET"])
@role_required("officer", "admin")
def officer_complaints():
    user_id = session.get("user_id")
    session_role = session.get("role")
    ward_filter = (request.args.get("ward") or request.args.get("ward_office") or "").strip()
    status_filter = request.args.get("status")
    priority_filter = request.args.get("priority")
    category_filter = request.args.get("category")
    search_query = request.args.get("search")
    assigned_to_me = (request.args.get("assigned_to_me") or "").lower() == "true"

    try:
        conn, cursor = get_cursor()
        live_role, live_ward = get_user_role_and_ward(cursor, user_id)
        if not live_role:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Account not found. Please log in again."}), 401
        effective_role = live_role

        where_clauses = []
        params = []

        if effective_role == "officer":
            if not live_ward:
                cursor.close()
                conn.close()
                return jsonify({
                    "status": "success",
                    "officer_id": user_id,
                    "assigned_ward": None,
                    "count": 0,
                    "complaints": [],
                    "message": "No ward assigned to your officer account. Contact Municipal Admin."
                }), 200
            if ward_filter and ward_filter.lower() != "all" and ward_filter != live_ward:
                cursor.close()
                conn.close()
                return jsonify({
                    "status": "error",
                    "message": f"Access denied. You can only view complaints in your assigned ward '{live_ward}'."
                }), 403
            where_clauses.append("c.ward_office = %s")
            params.append(live_ward)
            if assigned_to_me:
                where_clauses.append("ca.officer_id = %s")
                params.append(user_id)
        elif effective_role == "admin":
            if ward_filter and ward_filter.lower() != "all":
                where_clauses.append("c.ward_office = %s")
                params.append(ward_filter)

        if status_filter and status_filter.lower() != "all":
            where_clauses.append("c.status = %s")
            params.append(status_filter)

        if priority_filter and priority_filter.lower() != "all":
            where_clauses.append("c.priority = %s")
            params.append(priority_filter)

        if category_filter and category_filter.lower() != "all":
            where_clauses.append("c.category = %s")
            params.append(category_filter)

        if search_query:
            where_clauses.append("(c.title LIKE %s OR c.description LIKE %s OR c.location LIKE %s OR c.ward_office LIKE %s OR CAST(c.complaint_id AS CHAR) LIKE %s)")
            q = f"%{search_query}%"
            params.extend([q, q, q, q, q])

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        query = f"""
            SELECT 
                c.complaint_id, c.user_id, c.title, c.description, c.category, c.location, c.ward_office,
                c.priority, c.status, c.created_at, c.updated_at,
                u.full_name AS citizen_name, u.email AS citizen_email,
                ai.priority_score, ai.predicted_priority, ai.ai_recommendation,
                ca.assignment_id, ca.officer_id, ca.assigned_at,
                off_u.full_name AS assigned_officer_name,
                d.department_name AS assigned_department_name,
                d.department_name,
                (SELECT image_path FROM complaint_images WHERE complaint_id = c.complaint_id ORDER BY image_id DESC LIMIT 1) AS image_path
            FROM complaints c
            LEFT JOIN users u ON c.user_id = u.user_id
            LEFT JOIN ai_priority_assessments ai ON ai.assessment_id = (
                SELECT MAX(ai2.assessment_id) FROM ai_priority_assessments ai2 WHERE ai2.complaint_id = c.complaint_id
            )
            LEFT JOIN complaint_assignments ca ON ca.assignment_id = (
                SELECT MAX(ca2.assignment_id) FROM complaint_assignments ca2 WHERE ca2.complaint_id = c.complaint_id
            )
            LEFT JOIN users off_u ON ca.officer_id = off_u.user_id
            LEFT JOIN departments d ON ca.department_id = d.department_id
            {where_sql}
            ORDER BY 
                CASE c.priority 
                    WHEN 'Critical' THEN 1 
                    WHEN 'High' THEN 2 
                    WHEN 'Medium' THEN 3 
                    WHEN 'Low' THEN 4 
                    ELSE 5 
                END,
                c.created_at DESC
        """
        cursor.execute(query, tuple(params))
        complaints = cursor.fetchall()
        cursor.close()
        conn.close()

        for c in complaints:
            if c.get("created_at") and isinstance(c["created_at"], (datetime.date, datetime.datetime)):
                c["created_at"] = c["created_at"].isoformat()
            if c.get("updated_at") and isinstance(c["updated_at"], (datetime.date, datetime.datetime)):
                c["updated_at"] = c["updated_at"].isoformat()
            if c.get("assigned_at") and isinstance(c["assigned_at"], (datetime.date, datetime.datetime)):
                c["assigned_at"] = c["assigned_at"].isoformat()
            if c.get("priority_score") is not None:
                c["priority_score"] = float(c["priority_score"])

        return jsonify({
            "status": "success",
            "officer_id": user_id,
            "assigned_ward": live_ward if effective_role == "officer" else None,
            "count": len(complaints),
            "complaints": complaints
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# -------------------------------------------------------------
# PRIORITY 4: AI Assessment APIs
# -------------------------------------------------------------
@app.route("/api/complaints/<int:complaint_id>/ai-assess", methods=["POST"])
@role_required("officer", "admin")
def trigger_ai_assessment(complaint_id):
    try:
        conn, cursor = get_cursor()
        complaint, auth_err = authorize_complaint_access(
            cursor, complaint_id, session.get("user_id"), session.get("role")
        )
        if auth_err:
            cursor.close()
            conn.close()
            return auth_err

        ai_res = assess_complaint_priority(
            complaint["title"],
            complaint["description"],
            complaint["category"],
            complaint["location"]
        )

        # Update complaint priority
        cursor.execute(
            "UPDATE complaints SET priority = %s WHERE complaint_id = %s",
            (ai_res["predicted_priority"], complaint_id)
        )

        # Insert or update ai_priority_assessments
        cursor.execute(
            """INSERT INTO ai_priority_assessments (complaint_id, priority_score, predicted_priority, ai_recommendation)
               VALUES (%s, %s, %s, %s)""",
            (complaint_id, ai_res["priority_score"], ai_res["predicted_priority"], ai_res["ai_recommendation"])
        )
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "complaint_id": complaint_id,
            "assessment": ai_res
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/complaints/<int:complaint_id>/ai-assessment", methods=["GET"])
@login_required
def get_ai_assessment(complaint_id):
    try:
        conn, cursor = get_cursor()
        _, auth_err = authorize_complaint_access(
            cursor, complaint_id, session.get("user_id"), session.get("role")
        )
        if auth_err:
            cursor.close()
            conn.close()
            return auth_err
        cursor.execute(
            "SELECT * FROM ai_priority_assessments WHERE complaint_id = %s ORDER BY assessment_id DESC LIMIT 1",
            (complaint_id,)
        )
        assessment = cursor.fetchone()
        cursor.close()
        conn.close()

        if not assessment:
            return jsonify({"status": "error", "message": "No assessment found for this complaint"}), 404

        if assessment.get("assessed_at") and isinstance(assessment["assessed_at"], (datetime.date, datetime.datetime)):
            assessment["assessed_at"] = assessment["assessed_at"].isoformat()
        if assessment.get("priority_score") is not None:
            assessment["priority_score"] = float(assessment["priority_score"])

        return jsonify({
            "status": "success",
            "assessment": assessment
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# -------------------------------------------------------------
# PRIORITY 5: Additional Features (Comments, Feedback, Notifications, Admin, Analytics)
# -------------------------------------------------------------
@app.route("/api/complaints/<int:complaint_id>/comments", methods=["POST"])
@login_required
def add_comment(complaint_id):
    data = request.get_json(silent=True) or request.form.to_dict()
    comment_text = (data.get("comment_text") or "").strip()
    if not comment_text:
        return jsonify({"status": "error", "message": "Comment text is required"}), 400

    user_id = session.get("user_id")

    try:
        conn, cursor = get_cursor()
        _, auth_err = authorize_complaint_access(
            cursor, complaint_id, user_id, session.get("role")
        )
        if auth_err:
            cursor.close()
            conn.close()
            return auth_err
        cursor.execute(
            "INSERT INTO complaint_comments (complaint_id, user_id, comment_text) VALUES (%s, %s, %s)",
            (complaint_id, user_id, comment_text)
        )
        conn.commit()
        comment_id = cursor.lastrowid
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": "Comment posted successfully",
            "comment_id": comment_id
        }), 201

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/complaints/<int:complaint_id>/comments", methods=["GET"])
@login_required
def get_comments(complaint_id):
    try:
        conn, cursor = get_cursor()
        _, auth_err = authorize_complaint_access(
            cursor, complaint_id, session.get("user_id"), session.get("role")
        )
        if auth_err:
            cursor.close()
            conn.close()
            return auth_err
        cursor.execute(
            """SELECT c.*, u.full_name AS user_name, u.role AS user_role
               FROM complaint_comments c
               LEFT JOIN users u ON c.user_id = u.user_id
               WHERE c.complaint_id = %s ORDER BY c.created_at ASC""",
            (complaint_id,)
        )
        comments = cursor.fetchall()
        cursor.close()
        conn.close()

        for c in comments:
            if c.get("created_at") and isinstance(c["created_at"], (datetime.date, datetime.datetime)):
                c["created_at"] = c["created_at"].isoformat()

        return jsonify({
            "status": "success",
            "comments": comments
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/complaints/<int:complaint_id>/feedback", methods=["POST"])
@role_required("citizen")
def submit_feedback(complaint_id):
    data = request.get_json(silent=True) or request.form.to_dict()
    rating = data.get("rating")
    comments = data.get("comments") or ""

    try:
        rating = int(rating)
        if rating < 1 or rating > 5:
            return jsonify({"status": "error", "message": "Rating must be between 1 and 5 stars"}), 400
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Valid numerical rating (1-5) required"}), 400

    user_id = session.get("user_id")

    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id, status FROM complaints WHERE complaint_id = %s", (complaint_id,))
        owner = cursor.fetchone()
        if not owner:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Complaint not found"}), 404
        if owner.get("user_id") != user_id:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "You can only submit feedback for your own complaints."}), 403
        if owner.get("status") != "Resolved":
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Feedback can be submitted after a complaint is resolved."}), 400
        cursor.execute(
            "INSERT INTO feedback (complaint_id, user_id, rating, comments) VALUES (%s, %s, %s, %s)",
            (complaint_id, user_id, rating, comments)
        )
        conn.commit()
        feedback_id = cursor.lastrowid
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": "Feedback submitted successfully. Thank you!",
            "feedback_id": feedback_id
        }), 201

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/notifications", methods=["GET"])
@login_required
def get_notifications():
    user_id = session.get("user_id")
    try:
        conn, cursor = get_cursor()
        cursor.execute(
            "SELECT * FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 20",
            (user_id,)
        )
        notifications = cursor.fetchall()
        cursor.close()
        conn.close()

        for n in notifications:
            if n.get("created_at") and isinstance(n["created_at"], (datetime.date, datetime.datetime)):
                n["created_at"] = n["created_at"].isoformat()

        return jsonify({
            "status": "success",
            "notifications": notifications
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/notifications/<int:notification_id>/read", methods=["PUT"])
@login_required
def mark_notification_read(notification_id):
    try:
        conn, cursor = get_cursor()
        cursor.execute("UPDATE notifications SET is_read = 1 WHERE notification_id = %s AND user_id = %s", (notification_id, session.get("user_id")))
        if cursor.rowcount == 0:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Notification not found"}), 404
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"status": "success", "message": "Notification marked as read"}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/admin/users", methods=["GET"])
@role_required("admin")
def list_admin_users():
    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id, full_name, email, role, ward_office, created_at FROM users ORDER BY user_id ASC")
        users = cursor.fetchall()
        cursor.close()
        conn.close()

        for u in users:
            if u.get("created_at") and isinstance(u["created_at"], (datetime.date, datetime.datetime)):
                u["created_at"] = u["created_at"].isoformat()

        return jsonify({"status": "success", "users": users}), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/admin/users", methods=["POST"])
@role_required("admin")
def create_privileged_user():
    """Allows Admin to create officer (or citizen) accounts with ward assignment. Blocks duplicate admin creation."""
    data = request.get_json(silent=True) or request.form.to_dict()
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = (data.get("role") or "officer").strip().lower()
    ward_office = (data.get("ward_office") or "").strip() or None

    if not full_name or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify({"status": "error", "message": "A full name and valid email address are required."}), 400
    if len(password) < 8:
        return jsonify({"status": "error", "message": "Password must be at least 8 characters long."}), 400
    if role == "admin":
        return jsonify({"status": "error", "message": "Only one Admin account is permitted in the system."}), 409
    if role not in ["officer", "citizen"]:
        return jsonify({"status": "error", "message": "Role must be 'officer' or 'citizen'."}), 400

    if role == "officer":
        if not ward_office or ward_office not in PMC_WARD_OFFICES:
            return jsonify({"status": "error", "message": "Please select a valid PMC ward office for the officer."}), 400
    elif ward_office and ward_office not in PMC_WARD_OFFICES:
        return jsonify({"status": "error", "message": "Invalid PMC ward office selected."}), 400

    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "An account with this email already exists."}), 409

        pw_hash = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (full_name, email, password_hash, role, ward_office) VALUES (%s, %s, %s, %s, %s)",
            (full_name, email, pw_hash, role, ward_office)
        )
        conn.commit()
        new_id = cursor.lastrowid
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": f"Officer account created successfully for {full_name}.",
            "user": {
                "user_id": new_id,
                "full_name": full_name,
                "email": email,
                "role": role,
                "ward_office": ward_office
            }
        }), 201

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/admin/officers", methods=["GET"])
@role_required("admin")
def list_admin_officers():
    """List all municipal officers with their assigned ward and complaint workload counts."""
    ward_filter = (request.args.get("ward") or request.args.get("ward_office") or "").strip()
    try:
        conn, cursor = get_cursor()
        where_sql = "WHERE u.role = 'officer'"
        params = []
        if ward_filter and ward_filter.lower() != "all":
            if ward_filter == "__unassigned__":
                where_sql += " AND (u.ward_office IS NULL OR u.ward_office = '')"
            else:
                where_sql += " AND u.ward_office = %s"
                params.append(ward_filter)

        cursor.execute(f"""
            SELECT
                u.user_id, u.full_name, u.email, u.role, u.ward_office, u.created_at,
                (
                    SELECT COUNT(DISTINCT ca.complaint_id)
                    FROM complaint_assignments ca
                    JOIN complaints c ON ca.complaint_id = c.complaint_id
                    WHERE ca.officer_id = u.user_id
                      AND ca.assignment_id = (
                          SELECT MAX(ca2.assignment_id) FROM complaint_assignments ca2 WHERE ca2.complaint_id = c.complaint_id
                      )
                      AND c.status != 'Resolved'
                ) AS active_assigned_count,
                (
                    SELECT COUNT(*)
                    FROM complaints c2
                    WHERE c2.ward_office = u.ward_office AND c2.status != 'Resolved'
                ) AS ward_open_count
            FROM users u
            {where_sql}
            ORDER BY u.full_name ASC, u.user_id ASC
        """, tuple(params))
        officers = cursor.fetchall()
        cursor.close()
        conn.close()

        for o in officers:
            if o.get("created_at") and isinstance(o["created_at"], (datetime.date, datetime.datetime)):
                o["created_at"] = o["created_at"].isoformat()

        return jsonify({
            "status": "success",
            "count": len(officers),
            "officers": officers
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/admin/officers/<int:officer_id>/ward", methods=["PUT", "PATCH"])
@role_required("admin")
def update_officer_ward(officer_id):
    """Allow Admin to assign or change an officer's ward_office."""
    data = request.get_json(silent=True) or request.form.to_dict()
    ward_office = (data.get("ward_office") or "").strip()

    if not ward_office or ward_office not in PMC_WARD_OFFICES:
        return jsonify({"status": "error", "message": "Please select a valid PMC ward office"}), 400

    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id, full_name, email, role, ward_office FROM users WHERE user_id = %s", (officer_id,))
        officer = cursor.fetchone()
        if not officer:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Officer not found"}), 404
        if officer.get("role") != "officer":
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Target user is not an officer"}), 400

        old_ward = officer.get("ward_office")
        cursor.execute("UPDATE users SET ward_office = %s WHERE user_id = %s", (ward_office, officer_id))
        cursor.execute(
            """INSERT INTO notifications (user_id, complaint_id, message)
               VALUES (%s, NULL, %s)""",
            (officer_id, f"Municipal Admin assigned your jurisdiction to ward '{ward_office}'.")
        )
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": f"Officer '{officer['full_name']}' assigned to ward '{ward_office}'",
            "officer": {
                "user_id": officer_id,
                "full_name": officer["full_name"],
                "email": officer["email"],
                "old_ward_office": old_ward,
                "ward_office": ward_office
            }
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/admin/users/<int:user_id>", methods=["PUT", "PATCH"])
@role_required("admin")
def update_admin_user(user_id):
    """Allow Admin to update an officer's name, email, or assigned ward_office."""
    data = request.get_json(silent=True) or request.form.to_dict()
    full_name = (data.get("full_name") or "").strip()
    email = data.get("email")
    if email is not None:
        email = email.strip().lower()
    ward_office = data.get("ward_office")
    if ward_office is not None:
        ward_office = ward_office.strip()

    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id, full_name, email, role, ward_office FROM users WHERE user_id = %s", (user_id,))
        existing = cursor.fetchone()
        if not existing:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "User not found"}), 404

        new_name = full_name or existing["full_name"]
        new_email = existing["email"]
        if email is not None and email != "":
            if not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
                cursor.close()
                conn.close()
                return jsonify({"status": "error", "message": "Valid email address is required"}), 400
            if email != existing["email"]:
                cursor.execute("SELECT user_id FROM users WHERE email = %s AND user_id != %s", (email, user_id))
                if cursor.fetchone():
                    cursor.close()
                    conn.close()
                    return jsonify({"status": "error", "message": "Email already registered to another user"}), 409
                new_email = email

        new_ward = existing.get("ward_office")
        if ward_office is not None:
            if existing.get("role") == "officer" and ward_office not in PMC_WARD_OFFICES:
                cursor.close()
                conn.close()
                return jsonify({"status": "error", "message": "Officers must be assigned a valid PMC ward office"}), 400
            if ward_office and ward_office not in PMC_WARD_OFFICES:
                cursor.close()
                conn.close()
                return jsonify({"status": "error", "message": "Invalid PMC ward office"}), 400
            new_ward = ward_office or None

        cursor.execute(
            "UPDATE users SET full_name = %s, email = %s, ward_office = %s WHERE user_id = %s",
            (new_name, new_email, new_ward, user_id)
        )
        if existing.get("role") == "officer" and new_ward and new_ward != existing.get("ward_office"):
            cursor.execute(
                """INSERT INTO notifications (user_id, complaint_id, message)
                   VALUES (%s, NULL, %s)""",
                (user_id, f"Municipal Admin updated your assigned ward to '{new_ward}'.")
            )
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": f"Updated {existing['role']} '{new_name}'",
            "user": {
                "user_id": user_id,
                "full_name": new_name,
                "email": new_email,
                "role": existing["role"],
                "ward_office": new_ward
            }
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/admin/ward-stats", methods=["GET"])
@role_required("admin")
def get_admin_ward_stats():
    """Return complaint and officer statistics grouped across all 15 PMC wards."""
    try:
        conn, cursor = get_cursor()
        cursor.execute("""
            SELECT
                ward_office,
                COUNT(*) AS total_complaints,
                SUM(CASE WHEN status != 'Resolved' AND status != 'Rejected' THEN 1 ELSE 0 END) AS pending_complaints,
                SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) AS resolved_complaints,
                SUM(CASE WHEN priority = 'Critical' THEN 1 ELSE 0 END) AS critical_complaints,
                SUM(CASE WHEN priority = 'High' THEN 1 ELSE 0 END) AS high_complaints
            FROM complaints
            GROUP BY ward_office
        """)
        comp_rows = {r["ward_office"]: r for r in cursor.fetchall()}

        cursor.execute("""
            SELECT ward_office, COUNT(*) AS officer_count
            FROM users
            WHERE role = 'officer' AND ward_office IS NOT NULL AND ward_office != ''
            GROUP BY ward_office
        """)
        off_rows = {r["ward_office"]: int(r["officer_count"]) for r in cursor.fetchall()}

        cursor.close()
        conn.close()

        ward_stats = []
        for idx, ward in enumerate(PMC_WARD_OFFICES, start=1):
            c = comp_rows.get(ward, {})
            ward_stats.append({
                "ward_number": idx,
                "ward_office": ward,
                "total_complaints": int(c.get("total_complaints") or 0),
                "pending_complaints": int(c.get("pending_complaints") or 0),
                "resolved_complaints": int(c.get("resolved_complaints") or 0),
                "critical_complaints": int(c.get("critical_complaints") or 0),
                "high_complaints": int(c.get("high_complaints") or 0),
                "officer_count": off_rows.get(ward, 0)
            })

        return jsonify({
            "status": "success",
            "ward_stats": ward_stats
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/analytics", methods=["GET"])
@role_required("officer", "admin")
def get_analytics():
    """Generates live municipal analytics scoped by ward for officers and filterable by ward for admins."""
    user_id = session.get("user_id")
    session_role = session.get("role")
    requested_ward = (request.args.get("ward") or request.args.get("ward_office") or "").strip()
    days_param = (request.args.get("days") or "").strip().lower()

    try:
        conn, cursor = get_cursor()
        live_role, live_ward = get_user_role_and_ward(cursor, user_id)
        if not live_role:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Account not found. Please log in again."}), 401
        effective_role = live_role

        scope_ward = None
        if effective_role == "officer":
            if not live_ward:
                cursor.close()
                conn.close()
                return jsonify({
                    "status": "success",
                    "assigned_ward": None,
                    "metrics": {
                        "total_complaints": 0, "pending_complaints": 0, "resolved_complaints": 0,
                        "in_progress_complaints": 0, "critical_complaints": 0, "high_complaints": 0,
                        "resident_satisfaction_score": None, "total_feedback_count": 0,
                        "avg_turnaround_hours": None, "avg_ai_priority_score": None
                    },
                    "category_distribution": [],
                    "status_distribution": {},
                    "priority_distribution": {},
                    "ward_distribution": [],
                    "recent_complaints": []
                }), 200
            if requested_ward and requested_ward.lower() != "all" and requested_ward != live_ward:
                cursor.close()
                conn.close()
                return jsonify({
                    "status": "error",
                    "message": f"Access denied. Analytics are restricted to your assigned ward '{live_ward}'."
                }), 403
            scope_ward = live_ward
        elif effective_role == "admin":
            if requested_ward and requested_ward.lower() != "all":
                scope_ward = requested_ward

        where_parts = []
        param_list = []
        if scope_ward:
            where_parts.append("c.ward_office = %s")
            param_list.append(scope_ward)
        if days_param in ("7", "30"):
            where_parts.append("c.created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)")
            param_list.append(int(days_param))

        c_where = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""
        c_params = tuple(param_list)

        # 1. Total Complaints Count
        cursor.execute(f"SELECT COUNT(*) AS total FROM complaints c {c_where}", c_params)
        total_complaints = cursor.fetchone()["total"]

        # 2. Status Counts
        cursor.execute(f"""
            SELECT c.status, COUNT(*) AS count
            FROM complaints c
            {c_where}
            GROUP BY c.status
        """, c_params)
        status_rows = cursor.fetchall()
        status_counts = {r["status"]: r["count"] for r in status_rows}

        resolved_count = status_counts.get("Resolved", 0)
        in_progress_count = status_counts.get("In Progress", 0)
        submitted_count = status_counts.get("Submitted", 0)
        under_review_count = status_counts.get("Under Review", 0)
        assigned_count = status_counts.get("Assigned", 0)
        pending_count = submitted_count + under_review_count + assigned_count + in_progress_count

        # 3. Priority Breakdown
        cursor.execute(f"""
            SELECT c.priority, COUNT(*) AS count
            FROM complaints c
            {c_where}
            GROUP BY c.priority
        """, c_params)
        priority_rows = cursor.fetchall()
        priority_counts = {r["priority"]: r["count"] for r in priority_rows}
        critical_count = priority_counts.get("Critical", 0)
        high_count = priority_counts.get("High", 0)

        # 4. Department / Category Distribution
        cursor.execute(f"""
            SELECT c.category, COUNT(*) AS count
            FROM complaints c
            {c_where}
            GROUP BY c.category
            ORDER BY count DESC
        """, c_params)
        category_rows = cursor.fetchall()

        # 5. Resident Feedback Rating Average
        cursor.execute(f"""
            SELECT AVG(f.rating) AS avg_rating, COUNT(*) AS total_feedbacks
            FROM feedback f
            JOIN complaints c ON f.complaint_id = c.complaint_id
            {c_where}
        """, c_params)
        feedback_stat = cursor.fetchone()
        avg_rating = round(float(feedback_stat["avg_rating"]), 1) if feedback_stat and feedback_stat["avg_rating"] is not None else None
        total_feedbacks = feedback_stat["total_feedbacks"] if feedback_stat else 0

        # 6. Average AI Confidence / Priority Score
        cursor.execute(f"""
            SELECT AVG(ai.priority_score) AS avg_score, COUNT(*) AS assessed_count
            FROM ai_priority_assessments ai
            JOIN complaints c ON ai.complaint_id = c.complaint_id
            {c_where}
        """, c_params)
        ai_stat = cursor.fetchone()
        avg_ai_score = round(float(ai_stat["avg_score"]), 1) if ai_stat and ai_stat["avg_score"] is not None else None

        # 7. Average resolution time
        turnaround_parts = ["h.new_status = 'Resolved'"] + where_parts
        turnaround_where = "WHERE " + " AND ".join(turnaround_parts)
        cursor.execute(f"""
            SELECT AVG(TIMESTAMPDIFF(HOUR, c.created_at, h.changed_at)) AS avg_hours
            FROM complaints c
            JOIN complaint_status_history h ON h.complaint_id = c.complaint_id
            {turnaround_where}
        """, c_params)
        turnaround_stat = cursor.fetchone()
        avg_turnaround = round(float(turnaround_stat["avg_hours"]), 1) if turnaround_stat and turnaround_stat["avg_hours"] is not None else None

        # 8. Ward Distribution
        cursor.execute(f"""
            SELECT c.ward_office, COUNT(*) AS total_count,
                   SUM(CASE WHEN c.priority = 'Critical' THEN 1 ELSE 0 END) AS critical_count,
                   SUM(CASE WHEN c.priority = 'High' THEN 1 ELSE 0 END) AS high_count,
                   SUM(CASE WHEN c.status = 'Resolved' THEN 1 ELSE 0 END) AS resolved_count
            FROM complaints c
            {c_where}
            GROUP BY c.ward_office
            ORDER BY total_count DESC
        """, c_params)
        ward_rows = cursor.fetchall()
        for w in ward_rows:
            w["critical_count"] = int(w.get("critical_count") or 0)
            w["high_count"] = int(w.get("high_count") or 0)
            w["resolved_count"] = int(w.get("resolved_count") or 0)

        # 9. Recent Complaints (latest 5)
        cursor.execute(f"""
            SELECT c.complaint_id, c.title, c.category, c.ward_office, c.priority, c.status, c.created_at, u.full_name AS citizen_name
            FROM complaints c
            LEFT JOIN users u ON c.user_id = u.user_id
            {c_where}
            ORDER BY c.created_at DESC LIMIT 5
        """, c_params)
        recent_complaints = cursor.fetchall()
        for r in recent_complaints:
            if r.get("created_at") and isinstance(r["created_at"], (datetime.date, datetime.datetime)):
                r["created_at"] = r["created_at"].isoformat()

        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "assigned_ward": live_ward if effective_role == "officer" else None,
            "filtered_ward": scope_ward,
            "metrics": {
                "total_complaints": total_complaints,
                "pending_complaints": pending_count,
                "resolved_complaints": resolved_count,
                "in_progress_complaints": in_progress_count,
                "critical_complaints": critical_count,
                "high_complaints": high_count,
                "resident_satisfaction_score": avg_rating,
                "total_feedback_count": total_feedbacks,
                "avg_turnaround_hours": avg_turnaround,
                "avg_ai_priority_score": avg_ai_score
            },
            "category_distribution": category_rows,
            "status_distribution": status_counts,
            "priority_distribution": priority_counts,
            "ward_distribution": ward_rows,
            "recent_complaints": recent_complaints
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.after_request
def apply_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path in ("/", "/login", "/index.html", "/citizen", "/citizen.html", "/officer", "/officer.html", "/admin", "/admin.html", "/analytics", "/analytics.html"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
