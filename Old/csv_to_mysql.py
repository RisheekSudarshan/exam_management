import mysql.connector
import csv
import os

# Database and table definitions
DB_NAME = "smart_exam"
TABLES = {
    "students": """
        CREATE TABLE IF NOT EXISTS students (
            regno VARCHAR(20) PRIMARY KEY,
            name VARCHAR(100),
            fingerprint_id INT
        )
    """,
    "exams": """
        CREATE TABLE IF NOT EXISTS exams (
            subject VARCHAR(20),
            date DATE,
            room VARCHAR(10)
        )
    """,
    "classrooms": """
        CREATE TABLE IF NOT EXISTS classrooms (
            room_no VARCHAR(10) PRIMARY KEY,
            capacity INT
        )
    """,
    "student_subjects": """
        CREATE TABLE IF NOT EXISTS student_subjects (
            regno VARCHAR(20),
            subject VARCHAR(20)
        )
    """,
    "seating": """
        CREATE TABLE IF NOT EXISTS seating (
            regno VARCHAR(20),
            subject VARCHAR(20),
            seat_no VARCHAR(10),
            room VARCHAR(10)
        )
    """
}

# Connect to MySQL server
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="password"
)
cur = conn.cursor()

# Create database if not exists
cur.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
cur.execute(f"USE {DB_NAME}")

# Create tables if not exists
for table_name, ddl in TABLES.items():
    cur.execute(ddl)

# Function to load CSV into table
def load_csv_to_table(csv_file, table_name):
    with open(csv_file, newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        headers = next(reader)
        placeholders = ','.join(['%s'] * len(headers))
        insert_sql = f"INSERT INTO {table_name} ({','.join(headers)}) VALUES ({placeholders})"
        for row in reader:
            cur.execute(insert_sql, row)
    conn.commit()

# Map CSV files to table names
csv_table_map = {
    "students.csv": "students",
    "exams.csv": "exams",
    "classrooms.csv": "classrooms",
    "student_subjects.csv": "student_subjects"
}

# Load each CSV file into its table
for csv_file, table_name in csv_table_map.items():
    if os.path.exists(csv_file):
        print(f"Loading {csv_file} into {table_name}...")
        load_csv_to_table(csv_file, table_name)
    else:
        print(f"File {csv_file} not found.")

cur.close()
conn.close()
print("✅ All CSV files loaded into MySQL database.")
