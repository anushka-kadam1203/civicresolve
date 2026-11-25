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



# -------------------------------------------------------------
# Database Utility Functions
# -------------------------------------------------------------
def get_cursor():
    conn = db.get_db_connection()
    cursor = conn.cursor(dictionary=True)
    return conn, cursor

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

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
@app.route("/")
def serve_index():
    # If already signed in, send the user directly to the correct dashboard.
    if session.get("role") == "citizen":
        return redirect("/citizen.html")
    if session.get("role") in ("officer", "admin"):
        return redirect("/officer.html")
    return send_from_directory(".", "index.html")

@app.route("/citizen.html")
def serve_citizen():
    if session.get("role") != "citizen":
        return redirect("/")
    response = send_from_directory(".", "citizen.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.route("/officer.html")
def serve_officer():
    if session.get("role") not in ("officer", "admin"):
        return redirect("/")
    response = send_from_directory(".", "officer.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.route("/analytics.html")
def serve_analytics():
    if session.get("role") not in ("officer", "admin"):
        return redirect("/")
    response = send_from_directory(".", "analytics.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response

@app.route("/uploads/<path:filename>")
def serve_upload(filename):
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

    if not full_name:
        return jsonify({"status": "error", "message": "Full legal name is required"}), 400
    if not email or not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
        return jsonify({"status": "error", "message": "Valid email address is required"}), 400
    if len(password) < 8:
        return jsonify({"status": "error", "message": "Password must be at least 8 characters"}), 400

    # Role assignment: allow citizen or officer
    if requested_role in ["officer", "citizen"]:
        role = requested_role
    else:
        role = "citizen"

    # Validate ward office if citizen, or default to general office if not specified for officer
    if role == "citizen" and ward_office not in PMC_WARD_OFFICES:
        return jsonify({"status": "error", "message": "Please select a valid Pune Municipal Corporation ward office"}), 400
    if not ward_office:
        ward_office = PMC_WARD_OFFICES[0]  # Yerawada Vadgaonsheri as default PMC administrative jurisdiction

    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "An account with this email already exists"}), 409

        pw_hash = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (full_name, email, password_hash, role, ward_office) VALUES (%s, %s, %s, %s, %s)",
            (full_name, email, pw_hash, role, ward_office)
        )
        conn.commit()
        new_user_id = cursor.lastrowid
        cursor.close()
        conn.close()

        # Start a clean session after successful registration.
        session.clear()
        session.permanent = True
        session["user_id"] = new_user_id
        session["role"] = role
        session["email"] = email
        session["full_name"] = full_name

        return jsonify({
            "status": "success",
            "message": f"{role.capitalize()} registered successfully",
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

    if not email or not password:
        return jsonify({"status": "error", "message": "Email and password are required"}), 400

    try:
        conn, cursor = get_cursor()
        cursor.execute(
            "SELECT user_id, full_name, email, password_hash, role FROM users WHERE email = %s",
            (email,)
        )
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if not user:
            return jsonify({"status": "error", "message": "Invalid email or password"}), 401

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
            return jsonify({"status": "error", "message": "Invalid email or password"}), 401

        # Start a new session to avoid retaining any pre-login session values.
        session.clear()
        session.permanent = True
        session["user_id"] = user["user_id"]
        session["role"] = user["role"]
        session["email"] = user["email"]
        session["full_name"] = user["full_name"]

        return jsonify({
            "status": "success",
            "message": "Login successful",
            "user": {
                "user_id": user["user_id"],
                "full_name": user["full_name"],
                "email": user["email"],
                "role": user["role"]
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
        return jsonify({
            "status": "success",
            "authenticated": True,
            "user": {
                "user_id": session.get("user_id"),
                "full_name": session.get("full_name"),
                "email": session.get("email"),
                "role": session.get("role")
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
    # New form submissions use a verified Pune locality. The location fallback
    # keeps older API clients/Postman requests backward-compatible.
    if area:
        if area not in PUNE_AREAS:
            return jsonify({"status": "error", "message": "Please select a valid Pune area."}), 400
        location = f"{area} - {street_address}".strip(" -")
    else:
        location = (data.get("location") or "").strip()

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
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s AND role = 'citizen'", (user_id,))
        user_row = cursor.fetchone()
        if not user_row:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Citizen account not found. Please log in again."}), 401

        # Execute AI Priority Assessment Module
        ai_res = assess_complaint_priority(title, description, category, location)
        predicted_priority = ai_res["predicted_priority"]
        priority_score = ai_res["priority_score"]
        ai_recommendation = ai_res["ai_recommendation"]

        # Insert complaint into MySQL
        cursor.execute(
            """INSERT INTO complaints (user_id, title, description, category, location, priority, status)
               VALUES (%s, %s, %s, %s, %s, %s, 'Submitted')""",
            (user_id, title, description, category, location, predicted_priority)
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
            (complaint_id, user_id, f"Complaint filed by citizen. AI assessed priority as {predicted_priority} (Score: {priority_score}).")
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
            (user_id, complaint_id, f"Complaint #{complaint_id} '{title}' submitted successfully. Triage Priority: {predicted_priority}.")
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
    search_query = request.args.get("search")
    user_id_param = request.args.get("user_id")

    # If logged in as citizen, default to viewing own complaints unless admin/officer or explicit all=true
    current_user_id = session.get("user_id")
    current_role = session.get("role")

    where_clauses = []
    params = []

    if current_role == "citizen":
        where_clauses.append("c.user_id = %s")
        params.append(current_user_id)
    elif user_id_param:
        where_clauses.append("c.user_id = %s")
        params.append(int(user_id_param))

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
        where_clauses.append("(c.title LIKE %s OR c.description LIKE %s OR c.location LIKE %s OR CAST(c.complaint_id AS CHAR) LIKE %s)")
        q = f"%{search_query}%"
        params.extend([q, q, q, q])

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    query = f"""
        SELECT 
            c.complaint_id, c.user_id, c.title, c.description, c.category, c.location,
            c.priority, c.status, c.created_at, c.updated_at,
            u.full_name AS citizen_name, u.email AS citizen_email,
            ai.priority_score, ai.predicted_priority, ai.ai_recommendation,
            ca.assignment_id, ca.officer_id, off_u.full_name AS assigned_officer_name,
            d.department_name AS assigned_department_name,
            (SELECT image_path FROM complaint_images WHERE complaint_id = c.complaint_id ORDER BY image_id DESC LIMIT 1) AS image_path
        FROM complaints c
        LEFT JOIN users u ON c.user_id = u.user_id
        LEFT JOIN ai_priority_assessments ai ON c.complaint_id = ai.complaint_id
        LEFT JOIN complaint_assignments ca ON c.complaint_id = ca.complaint_id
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

    try:
        conn, cursor = get_cursor()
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

        # Main complaint details
        cursor.execute(
            """SELECT c.*, u.full_name AS citizen_name, u.email AS citizen_email
               FROM complaints c
               LEFT JOIN users u ON c.user_id = u.user_id
               WHERE c.complaint_id = %s""",
            (complaint_id,)
        )
        complaint = cursor.fetchone()
        if not complaint:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Complaint not found"}), 404
        if session.get("role") == "citizen" and complaint.get("user_id") != session.get("user_id"):
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "You can only view your own complaints."}), 403

        # AI assessment
        cursor.execute(
            "SELECT * FROM ai_priority_assessments WHERE complaint_id = %s ORDER BY assessment_id DESC LIMIT 1",
            (complaint_id,)
        )
        ai_assessment = cursor.fetchone()

        # Current assignment
        cursor.execute(
            """SELECT ca.*, u.full_name AS officer_name, u.email AS officer_email, d.department_name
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
    officer_id = session.get("user_id")
    department_id = data.get("department_id")
    dept_name = data.get("department_name")

    try:
        conn, cursor = get_cursor()

        cursor.execute("SELECT complaint_id, status, user_id, title FROM complaints WHERE complaint_id = %s", (complaint_id,))
        comp = cursor.fetchone()
        if not comp:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Complaint not found"}), 404

        # If department_name is given instead of id, resolve id
        if not department_id and dept_name:
            cursor.execute("SELECT department_id FROM departments WHERE department_name = %s", (dept_name,))
            dept_row = cursor.fetchone()
            if dept_row:
                department_id = dept_row["department_id"]

        # Default department if not found
        if not department_id:
            department_id = 1

        # Admins may select an officer; officers assign work to themselves.
        if session.get("role") == "admin" and data.get("officer_id"):
            officer_id = data.get("officer_id")
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s AND role = 'officer'", (officer_id,))
        if not cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "A valid officer account is required for assignment."}), 400

        # Insert or update assignment
        cursor.execute(
            """INSERT INTO complaint_assignments (complaint_id, officer_id, department_id, assignment_status)
               VALUES (%s, %s, %s, 'Assigned')""",
            (complaint_id, officer_id, department_id)
        )
        assignment_id = cursor.lastrowid

        # Update complaint status to 'Assigned'
        old_status = comp["status"]
        new_status = "Assigned"

        cursor.execute("UPDATE complaints SET status = %s WHERE complaint_id = %s", (new_status, complaint_id))

        # Record in complaint_status_history
        changed_by = session.get("user_id") or officer_id
        remarks = data.get("remarks") or f"Assigned to Department #{department_id} (Officer ID #{officer_id})."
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
                (comp["user_id"], complaint_id, f"Your complaint #{complaint_id} has been assigned to the responsible department for field action.")
            )

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": "Complaint successfully assigned to department and officer",
            "assignment_id": assignment_id,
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

        # Fetch current status, priority & user_id
        cursor.execute("SELECT status, priority, user_id, title FROM complaints WHERE complaint_id = %s", (complaint_id,))
        complaint = cursor.fetchone()
        if not complaint:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Complaint not found"}), 404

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
    officer_id = session.get("user_id")
    try:
        conn, cursor = get_cursor()
        query = """
            SELECT 
                c.complaint_id, c.user_id, c.title, c.description, c.category, c.location,
                c.priority, c.status, c.created_at, c.updated_at,
                u.full_name AS citizen_name,
                ai.priority_score, ai.predicted_priority, ai.ai_recommendation,
                ca.assignment_id, ca.assigned_at, d.department_name
            FROM complaints c
            LEFT JOIN users u ON c.user_id = u.user_id
            LEFT JOIN ai_priority_assessments ai ON c.complaint_id = ai.complaint_id
            LEFT JOIN complaint_assignments ca ON c.complaint_id = ca.complaint_id
            LEFT JOIN departments d ON ca.department_id = d.department_id
            WHERE ca.officer_id = %s OR c.status IN ('Submitted', 'Under Review', 'Assigned', 'In Progress')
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
        cursor.execute(query, (officer_id,))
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
            "officer_id": officer_id,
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
        cursor.execute("SELECT * FROM complaints WHERE complaint_id = %s", (complaint_id,))
        complaint = cursor.fetchone()
        if not complaint:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Complaint not found"}), 404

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
        if session.get("role") == "citizen":
            cursor.execute("SELECT user_id FROM complaints WHERE complaint_id = %s", (complaint_id,))
            owner = cursor.fetchone()
            if not owner or owner.get("user_id") != session.get("user_id"):
                cursor.close()
                conn.close()
                return jsonify({"status": "error", "message": "You can only view assessments for your own complaints."}), 403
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
        cursor.execute("SELECT user_id FROM complaints WHERE complaint_id = %s", (complaint_id,))
        owner = cursor.fetchone()
        if not owner:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Complaint not found"}), 404
        if session.get("role") == "citizen" and owner.get("user_id") != user_id:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "You can only comment on your own complaints."}), 403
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
        cursor.execute("SELECT user_id FROM complaints WHERE complaint_id = %s", (complaint_id,))
        owner = cursor.fetchone()
        if not owner:
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Complaint not found"}), 404
        if session.get("role") == "citizen" and owner.get("user_id") != session.get("user_id"):
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "You can only view comments on your own complaints."}), 403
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
        cursor.execute("SELECT user_id, full_name, email, role, created_at FROM users ORDER BY user_id ASC")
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
    """Allows admins to create officer or admin accounts securely."""
    data = request.get_json(silent=True) or request.form.to_dict()
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = (data.get("role") or "").strip().lower()

    if not full_name or not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
        return jsonify({"status": "error", "message": "A name and valid email are required"}), 400
    if len(password) < 8:
        return jsonify({"status": "error", "message": "Password must be at least 8 characters"}), 400
    if role not in ["officer", "admin", "citizen"]:
        return jsonify({"status": "error", "message": "Role must be 'officer', 'admin', or 'citizen'"}), 400

    try:
        conn, cursor = get_cursor()
        cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({"status": "error", "message": "Email already registered"}), 409

        pw_hash = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
            (full_name, email, pw_hash, role)
        )
        conn.commit()
        new_id = cursor.lastrowid
        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
            "message": f"User created successfully with role '{role}'",
            "user": {"user_id": new_id, "full_name": full_name, "email": email, "role": role}
        }), 201

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/analytics", methods=["GET"])
@role_required("officer", "admin")
def get_analytics():
    """Generates live municipal analytics directly from the MySQL civicresolve_db tables."""
    try:
        conn, cursor = get_cursor()

        # 1. Total Complaints Count
        cursor.execute("SELECT COUNT(*) AS total FROM complaints")
        total_complaints = cursor.fetchone()["total"]

        # 2. Status Counts
        cursor.execute("""
            SELECT status, COUNT(*) AS count
            FROM complaints
            GROUP BY status
        """)
        status_rows = cursor.fetchall()
        status_counts = {r["status"]: r["count"] for r in status_rows}

        resolved_count = status_counts.get("Resolved", 0)
        in_progress_count = status_counts.get("In Progress", 0)
        submitted_count = status_counts.get("Submitted", 0)
        under_review_count = status_counts.get("Under Review", 0)
        assigned_count = status_counts.get("Assigned", 0)
        pending_count = submitted_count + under_review_count + assigned_count + in_progress_count

        # 3. Priority Breakdown
        cursor.execute("""
            SELECT priority, COUNT(*) AS count
            FROM complaints
            GROUP BY priority
        """)
        priority_rows = cursor.fetchall()
        priority_counts = {r["priority"]: r["count"] for r in priority_rows}
        critical_count = priority_counts.get("Critical", 0)
        high_count = priority_counts.get("High", 0)

        # 4. Department / Category Distribution
        cursor.execute("""
            SELECT category, COUNT(*) AS count
            FROM complaints
            GROUP BY category
            ORDER BY count DESC
        """)
        category_rows = cursor.fetchall()

        # 5. Resident Feedback Rating Average
        cursor.execute("SELECT AVG(rating) AS avg_rating, COUNT(*) AS total_feedbacks FROM feedback")
        feedback_stat = cursor.fetchone()
        avg_rating = round(float(feedback_stat["avg_rating"]), 1) if feedback_stat and feedback_stat["avg_rating"] is not None else None
        total_feedbacks = feedback_stat["total_feedbacks"] if feedback_stat else 0

        # 6. Average AI Confidence / Priority Score
        cursor.execute("SELECT AVG(priority_score) AS avg_score, COUNT(*) AS assessed_count FROM ai_priority_assessments")
        ai_stat = cursor.fetchone()
        avg_ai_score = round(float(ai_stat["avg_score"]), 1) if ai_stat and ai_stat["avg_score"] is not None else None

        # 7. Average resolution time, measured from complaint creation to the
        # first recorded transition to Resolved. NULL means there is no sample.
        cursor.execute("""
            SELECT AVG(TIMESTAMPDIFF(HOUR, c.created_at, h.changed_at)) AS avg_hours
            FROM complaints c
            JOIN complaint_status_history h ON h.complaint_id = c.complaint_id
            WHERE h.new_status = 'Resolved'
        """)
        turnaround_stat = cursor.fetchone()
        avg_turnaround = round(float(turnaround_stat["avg_hours"]), 1) if turnaround_stat and turnaround_stat["avg_hours"] is not None else None

        # 8. Recent Complaints (latest 5)
        cursor.execute("""
            SELECT c.complaint_id, c.title, c.category, c.priority, c.status, c.created_at, u.full_name AS citizen_name
            FROM complaints c
            LEFT JOIN users u ON c.user_id = u.user_id
            ORDER BY c.created_at DESC LIMIT 5
        """)
        recent_complaints = cursor.fetchall()
        for r in recent_complaints:
            if r.get("created_at") and isinstance(r["created_at"], (datetime.date, datetime.datetime)):
                r["created_at"] = r["created_at"].isoformat()

        cursor.close()
        conn.close()

        return jsonify({
            "status": "success",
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
            "recent_complaints": recent_complaints
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.after_request
def apply_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path in ("/citizen.html", "/officer.html", "/analytics.html"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
