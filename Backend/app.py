from flask import Flask, request, jsonify, session
from flask_cors import CORS
import mysql.connector
from mysql.connector import Error
from werkzeug.security import generate_password_hash, check_password_hash
import datetime
import csv
from io import StringIO
from flask import Flask, request, jsonify, session
import pandas as pd

app = Flask(__name__)
app.secret_key = 'something'  # Change to a strong secret for production

TABLES = ["students", "subjects", "slots", "rooms"]

# Enable CORS so frontend can call backend
CORS(app, supports_credentials=True, origins=["http://127.0.0.1:8000", "http://localhost:8000"])

DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'password',
    'database': 'exam_management'
}

def get_db():
    return mysql.connector.connect(**DB_CONFIG) 

# ---------- Helper: Connect to DB ----------
def get_db_connection():
    return mysql.connector.connect(**DB_CONFIG)

def format_timedelta(val):
    if val is None:
        return ""
    if isinstance(val, datetime.date) and not isinstance(val, datetime.datetime):
        return val.strftime("%Y-%m-%d")       # DATE
    elif isinstance(val, datetime.datetime):
        return val.strftime("%Y-%m-%d %H:%M") # DATETIME
    elif isinstance(val, datetime.timedelta):
        total_seconds = int(val.total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        return f"{hours:02d}:{minutes:02d}"  # TIME
    else:
        return str(val)  


def create_default_admin():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM admin")
        count = cursor.fetchone()[0]
        if count == 0:
            default_username = 'admin'
            default_password = 'admin123'  # change as needed
            password_hash = generate_password_hash(default_password)
            cursor.execute("""
                INSERT INTO admin (username, password_hash, full_name, email)
                VALUES (%s, %s, %s, %s)
            """, (default_username, password_hash, 'Super Admin', 'admin@example.com'))
            conn.commit()
            print(f"Default admin created: {default_username} / {default_password}")
        else:
            print("Admin already exists.")
    except Error as e:
        print("Error checking/creating default admin:", e)
    finally:
        cursor.close()
        conn.close()

# Call it on startup
create_default_admin()


# ---------- Admin Login ----------
@app.route('/api/admin/login', methods=['POST'])
def admin_login():
    data = request.json
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({"error": "Missing username or password"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM admin WHERE username = %s", (username,))
        admin = cursor.fetchone()
        if admin and check_password_hash(admin['password_hash'], password):
            print("yay")
            session['admin_id'] = admin['admin_id']
            session['username'] = admin['username']
            return jsonify({"message": "Login successful"})
        else:
            print("nay")
            return jsonify({"error": "Invalid username or password"}), 401

    finally:
        cursor.close()
        conn.close()

# ---------- Admin Logout ----------
@app.route('/api/admin/logout', methods=['POST'])
def admin_logout():
    session.clear()
    return jsonify({"message": "Logged out successfully"})

# ---------- Decorator: Admin Required ----------
def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'admin_id' not in session:
            return jsonify({"error": "Admin login required"}), 401
        return f(*args, **kwargs)
    return decorated

# ---------- User API: Get Exams ----------
@app.route('/api/get_all_exams', methods=['GET'])
def get_all_exams():
    if 'username' not in session:
        return jsonify({'error': 'Admin login required'}), 403

    df = pd.read_excel('exam_data.xlsx')
    data = df.to_dict(orient='records')
    print(data)
    return jsonify(data)


@app.route("/api/admin/<table_type>", methods=["GET"])
@admin_required
def get_table(table_type):
    if table_type not in TABLES:
        return jsonify({"error": "Invalid table type"}), 400
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"SELECT * FROM {table_type}")
    data = cursor.fetchall()
    cursor.close()
    conn.close()
    if(table_type == "slots"):
        for entry in data:
            entry["date"] = format_timedelta(entry["date"])
            entry["start_time"] = format_timedelta(entry["start_time"])
            entry["end_time"] = format_timedelta(entry["end_time"])
    return jsonify(data)

# ------------------ Add Entry ------------------
@app.route("/api/admin/<table_type>", methods=["POST"])
@admin_required
def add_entry(table_type):
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    if table_type == "students":
        cursor.execute(
            "INSERT INTO students (reg_no, name, dept, semester) VALUES (%s,%s,%s,%s)",
            (data.get("reg_no"), data.get("name"), data.get("dept"), data.get("semester"))
        )
    elif table_type == "subjects":
        cursor.execute(
            "INSERT INTO subjects (code, name, difficulty) VALUES (%s,%s,%s)",
            (data.get("code"), data.get("name"), data.get("difficulty"))
        )
    elif table_type == "slots":
        cursor.execute(
            "INSERT INTO slots (date, start_time, end_time) VALUES (%s,%s,%s)",
            (data.get("date"), data.get("start_time"), data.get("end_time"))
        )
    elif table_type == "rooms":
        cursor.execute(
            "INSERT INTO rooms (name, capacity) VALUES (%s,%s)",
            (data.get("name"), data.get("capacity"))
        )
    else:
        return jsonify({"error": "Invalid table type"}), 400
    conn.commit()
    cursor.close()
    conn.close()
    return jsonify({"message": f"{table_type[:-1].capitalize()} added successfully"})

# ------------------ Update Table ------------------
@app.route("/api/admin/update_table/<table_type>", methods=["POST"])
@admin_required
def update_table(table_type):
    if table_type not in TABLES:
        return jsonify({"error": "Invalid table type"}), 400
    updated_data = request.json.get("data", [])
    if not updated_data:
        return jsonify({"error": "No data provided"}), 400
    conn = get_db()
    cursor = conn.cursor()
    
    # Clear existing table
    cursor.execute(f"DELETE FROM {table_type}")

    # Insert updated data
    for row in updated_data:
        if table_type == "students":
            cursor.execute(
                "INSERT INTO students (reg_no, name, dept, semester) VALUES (%s,%s,%s,%s)",
                (row.get("reg_no"), row.get("name"), row.get("dept"), row.get("semester"))
            )
        elif table_type == "subjects":
            cursor.execute(
                "INSERT INTO subjects (code, name, difficulty) VALUES (%s,%s,%s)",
                (row.get("code"), row.get("name"), row.get("difficulty"))
            )
        elif table_type == "slots":
            cursor.execute(
                "INSERT INTO slots (date, start_time, end_time) VALUES (%s,%s,%s)",
                (row.get("date"), row.get("start_time"), row.get("end_time"))
            )
        elif table_type == "rooms":
            cursor.execute(
                "INSERT INTO rooms (name, capacity) VALUES (%s,%s)",
                (row.get("name"), row.get("capacity"))
            )
    conn.commit()
    cursor.close()
    conn.close()
    return jsonify({"message": f"{table_type.capitalize()} table updated successfully"})

@app.route('/api/student_exams', methods=['GET'])
def get_student_exams():
    reg_no = request.args.get('reg_no')
    if not reg_no:
        return jsonify({"error": "Missing register number"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT student_id, name FROM students WHERE reg_no = %s", (reg_no,))
        student = cursor.fetchone()
        if not student:
            return jsonify({"error": "Student not found"}), 404
        student_id = student['student_id']

        cursor.execute("""
        SELECT s.code AS subject_code, s.name AS subject_name,
               sl.date AS exam_date, sl.start_time, sl.end_time,
               r.name AS room_name
        FROM seating seat
        JOIN subjects s ON seat.subject_id = s.subject_id
        JOIN slots sl ON seat.slot_id = sl.slot_id
        JOIN rooms r ON seat.room_id = r.room_id
        WHERE seat.student_id = %s
        ORDER BY sl.date, sl.start_time
        """, (student_id,))
        exams = cursor.fetchall()
        print(exams)
        response = {
            "student_name": student['name'],
            "reg_no": reg_no,
            "exams": [
                {
                    "subject_code": exam["subject_code"],
                    "subject_name": exam["subject_name"],
                    "exam_date": format_timedelta(exam["exam_date"]),
                    "start_time": format_timedelta(exam["start_time"]),
                    "end_time": format_timedelta(exam["end_time"]),
                    "room_name": exam["room_name"]
                }
                for exam in exams
            ]
        }
        return jsonify(response)

    except Error as e:
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        conn.close()

# ---------- Admin CRUD APIs ----------

@app.route('/api/admin/upload_csv/<data_type>', methods=['POST'])
@admin_required
def upload_csv(data_type):
    """
    Upload CSV for students, subjects, rooms, or slots.
    """
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    file = request.files['file']
    if not file.filename.endswith('.csv'):
        return jsonify({"error": "Only CSV files are allowed"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        csv_data = StringIO(file.read().decode('utf-8'))
        reader = csv.DictReader(csv_data)
        count = 0

        if data_type == 'students':
            for row in reader:
                cursor.execute("""
                    INSERT INTO students (reg_no, name, dept, semester)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE name=%s, dept=%s, semester=%s
                """, (row['reg_no'], row['name'], row['dept'], row['semester'],
                      row['name'], row['dept'], row['semester']))
                count += 1

        elif data_type == 'subjects':
            for row in reader:
                cursor.execute("""
                    INSERT INTO subjects (code, name, difficulty)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE name=%s, difficulty=%s
                """, (row['code'], row['name'], row.get('difficulty', 0),
                      row['name'], row.get('difficulty', 0)))
                count += 1

        elif data_type == 'rooms':
            for row in reader:
                cursor.execute("""
                    INSERT INTO rooms (name, capacity)
                    VALUES (%s, %s)
                    ON DUPLICATE KEY UPDATE capacity=%s
                """, (row['name'], row['capacity'], row['capacity']))
                count += 1

        elif data_type == 'slots':
            for row in reader:
                cursor.execute("""
                    INSERT INTO slots (date, start_time, end_time)
                    VALUES (%s, %s, %s)
                """, (row['date'], row['start_time'], row['end_time']))
                count += 1
        else:
            return jsonify({"error": "Invalid data type"}), 400

        conn.commit()
        return jsonify({"message": f"{count} records uploaded successfully."})
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        conn.close()


@app.route('/api/admin/students', methods=['POST'])
@admin_required
def add_student():
    data = request.json
    reg_no = data.get('reg_no')
    name = data.get('name')
    dept = data.get('dept')
    semester = data.get('semester')

    if not reg_no or not name:
        return jsonify({"error": "Missing required fields"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO students (reg_no, name, dept, semester)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE name=%s, dept=%s, semester=%s
        """, (reg_no, name, dept, semester, name, dept, semester))
        conn.commit()
        return jsonify({"message": "Student added/updated successfully"})
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/subjects', methods=['POST'])
@admin_required
def add_subject():
    data = request.json
    code = data.get('code')
    name = data.get('name')
    difficulty = data.get('difficulty', 0)

    if not code or not name:
        return jsonify({"error": "Missing required fields"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO subjects (code, name, difficulty)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE name=%s, difficulty=%s
        """, (code, name, difficulty, name, difficulty))
        conn.commit()
        return jsonify({"message": "Subject added/updated successfully"})
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/slots', methods=['POST'])
@admin_required
def add_slot():
    data = request.json
    date = data.get('date')
    start_time = data.get('start_time')
    end_time = data.get('end_time')

    if not date or not start_time or not end_time:
        return jsonify({"error": "Missing required fields"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO slots (date, start_time, end_time)
            VALUES (%s, %s, %s)
        """, (date, start_time, end_time))
        conn.commit()
        return jsonify({"message": "Slot added successfully"})
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/rooms', methods=['POST'])
@admin_required
def add_room():
    data = request.json
    name = data.get('name')
    capacity = data.get('capacity')

    if not name or not capacity:
        return jsonify({"error": "Missing required fields"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO rooms (name, capacity)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE capacity=%s
        """, (name, capacity, capacity))
        conn.commit()
        return jsonify({"message": "Room added/updated successfully"})
    finally:
        cursor.close()
        conn.close()

# ---------- Admin: View Student Exams ----------
@app.route('/api/admin/student_exams/<reg_no>', methods=['GET'])
@admin_required
def admin_view_student_exams(reg_no):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT student_id, name FROM students WHERE reg_no=%s", (reg_no,))
        student = cursor.fetchone()
        if not student:
            return jsonify({"error": "Student not found"}), 404

        cursor.execute("""
            SELECT s.code AS subject_code, s.name AS subject_name,
                   sl.date AS exam_date, sl.start_time, sl.end_time,
                   r.name AS room_name
            FROM seating seat
            JOIN subjects s ON seat.subject_id = s.subject_id
            JOIN slots sl ON seat.slot_id = sl.slot_id
            JOIN rooms r ON seat.room_id = r.room_id
            WHERE seat.student_id = %s
            ORDER BY sl.date, sl.start_time
        """, (student['student_id'],))
        exams = cursor.fetchall()

        return jsonify({
            "student_name": student['name'],
            "reg_no": reg_no,
            "exams": [
                {
                    "subject_code": exam["subject_code"],
                    "subject_name": exam["subject_name"],
                    "exam_date": format_timedelta(exam["exam_date"]),
                    "start_time": format_timedelta(exam["start_time"]),
                    "end_time": format_timedelta(exam["end_time"]),
                    "room_name": exam["room_name"]
                }
                for exam in exams
            ]
        })
    finally:
        cursor.close()
        conn.close()

# ---------- Admin: Generate Timetable & Seating ----------
@app.route('/api/admin/generate_timetable', methods=['POST'])
@admin_required
def generate_timetable():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM subjects ORDER BY difficulty DESC")
        subjects = cursor.fetchall()
        cursor.execute("SELECT * FROM slots ORDER BY date, start_time")
        slots = cursor.fetchall()
        if not subjects or not slots:
            return jsonify({"error": "Subjects or slots not available"}), 400

        # Clear existing timetable and seating
        cursor.execute("DELETE FROM exam_timetable")
        cursor.execute("DELETE FROM seating")
        conn.commit()

        # Assign subjects to slots
        for i, subject in enumerate(subjects):
            slot = slots[i % len(slots)]
            cursor.execute(
                "INSERT INTO exam_timetable (subject_id, slot_id) VALUES (%s, %s)",
                (subject['subject_id'], slot['slot_id'])
            )
        conn.commit()

        # Assign students to rooms
        cursor.execute("SELECT * FROM students ORDER BY reg_no")
        students = cursor.fetchall()
        cursor.execute("SELECT * FROM rooms ORDER BY room_id")
        rooms = cursor.fetchall()

        for slot in slots:
            student_index = 0
            for room in rooms:
                capacity = room['capacity']
                for _ in range(capacity):
                    if student_index >= len(students):
                        break
                    student = students[student_index]
                    # Find which subject is in this slot
                    cursor.execute("SELECT subject_id FROM exam_timetable WHERE slot_id=%s", (slot['slot_id'],))
                    subject_row = cursor.fetchone()
                    if subject_row:
                        subject_id = subject_row['subject_id']
                        cursor.execute("""
                            INSERT INTO seating (room_id, student_id, subject_id, slot_id)
                            VALUES (%s, %s, %s, %s)
                        """, (room['room_id'], student['student_id'], subject_id, slot['slot_id']))
                        student_index += 1
        conn.commit()
        return jsonify({"message": "Timetable and seating generated successfully"})

    except Error as e:
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        conn.close()

# ---------- Run App ----------
if __name__ == "__main__":
    app.run(debug=True, host='0.0.0.0', port=5000)
