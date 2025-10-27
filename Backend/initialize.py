import mysql.connector
from mysql.connector import errorcode

DB_NAME = "exam_management"

TABLES = {}

TABLES['students'] = (
    """
    CREATE TABLE students (
        student_id INT AUTO_INCREMENT PRIMARY KEY,
        reg_no VARCHAR(20) UNIQUE NOT NULL,
        name VARCHAR(100) NOT NULL,
        dept VARCHAR(50),
        semester INT
    )
    """
)

TABLES['subjects'] = (
    """
    CREATE TABLE subjects (
        subject_id INT AUTO_INCREMENT PRIMARY KEY,
        code VARCHAR(20) UNIQUE NOT NULL,
        name VARCHAR(100) NOT NULL,
        difficulty INT CHECK (difficulty BETWEEN 0 AND 10)
    )
    """
)

TABLES['slots'] = (
    """
    CREATE TABLE slots (
        slot_id INT AUTO_INCREMENT PRIMARY KEY,
        date DATE NOT NULL,
        start_time TIME NOT NULL,
        end_time TIME NOT NULL
    )
    """
)

TABLES['exam_timetable'] = (
    """
    CREATE TABLE exam_timetable (
        timetable_id INT AUTO_INCREMENT PRIMARY KEY,
        subject_id INT,
        slot_id INT,
        FOREIGN KEY (subject_id) REFERENCES subjects(subject_id)
            ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (slot_id) REFERENCES slots(slot_id)
            ON DELETE CASCADE ON UPDATE CASCADE
    )
    """
)

TABLES['rooms'] = (
    """
    CREATE TABLE rooms (
        room_id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(50) UNIQUE NOT NULL,
        capacity INT NOT NULL
    )
    """
)

TABLES['seating'] = (
    """
    CREATE TABLE seating (
        seat_id INT AUTO_INCREMENT PRIMARY KEY,
        room_id INT,
        student_id INT,
        subject_id INT,
        slot_id INT,
        FOREIGN KEY (room_id) REFERENCES rooms(room_id)
            ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (student_id) REFERENCES students(student_id)
            ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (subject_id) REFERENCES subjects(subject_id)
            ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (slot_id) REFERENCES slots(slot_id)
            ON DELETE CASCADE ON UPDATE CASCADE
    )
    """
)

TABLES['attendance'] = (
    """
    CREATE TABLE attendance (
        attendance_id INT AUTO_INCREMENT PRIMARY KEY,
        student_id INT,
        slot_id INT,
        entry_time DATETIME,
        exit_time DATETIME,
        FOREIGN KEY (student_id) REFERENCES students(student_id)
            ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (slot_id) REFERENCES slots(slot_id)
            ON DELETE CASCADE ON UPDATE CASCADE
    )
    """
)

TABLES['fingerprint_data'] = (
    """
    CREATE TABLE fingerprint_data (
        fp_id INT AUTO_INCREMENT PRIMARY KEY,
        student_id INT UNIQUE,
        fingerprint_id VARCHAR(50) NOT NULL,
        FOREIGN KEY (student_id) REFERENCES students(student_id)
            ON DELETE CASCADE ON UPDATE CASCADE
    )
    """
)

TABLES['admin'] = (
    """
    CREATE TABLE admin (
        admin_id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(50) UNIQUE NOT NULL,
        password_hash VARCHAR(255) NOT NULL,
        full_name VARCHAR(100),
        email VARCHAR(100)
    )
    """
)

# ---------- Database Creation / Reset ----------
def create_database(cursor):
    try:
        # Drop database if exists
        cursor.execute(f"DROP DATABASE IF EXISTS {DB_NAME}")
        print(f"Database '{DB_NAME}' dropped.")

        # Create database fresh
        cursor.execute(f"CREATE DATABASE {DB_NAME} DEFAULT CHARACTER SET 'utf8'")
        print(f"Database '{DB_NAME}' created.")
    except mysql.connector.Error as err:
        print(f"Failed creating database: {err}")

def main():
    try:
        cnx = mysql.connector.connect(user='root', password='password')
        cursor = cnx.cursor()

        # Drop and recreate database
        create_database(cursor)
        cursor.execute(f"USE {DB_NAME}")

        # Create all tables
        for name, ddl in TABLES.items():
            print(f"Creating table {name}...", end=' ')
            cursor.execute(ddl)
            print("OK")

        cursor.close()
        cnx.close()
        print("\n✅ Database reset and tables created with cascading updates/deletes!")

    except mysql.connector.Error as err:
        print(f"❌ Database error: {err}")

if __name__ == "__main__":
    main()
