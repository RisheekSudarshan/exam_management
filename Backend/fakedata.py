import mysql.connector
from mysql.connector import Error
from faker import Faker
import random
from datetime import datetime, timedelta

DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'password',
    'database': 'exam_management'
}

fake = Faker()

def get_db_connection():
    return mysql.connector.connect(**DB_CONFIG)

def add_students(n=50):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        for _ in range(n):
            reg_no = f"R{random.randint(1000,9999)}"
            name = fake.name()
            dept = random.choice(['CSE','ECE','ME','CE','EE'])
            semester = random.randint(1,8)
            cursor.execute("""
                INSERT INTO students (reg_no, name, dept, semester)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE name=%s, dept=%s, semester=%s
            """, (reg_no, name, dept, semester, name, dept, semester))
        conn.commit()
        print(f"Added {n} students.")
    finally:
        cursor.close()
        conn.close()

def add_subjects(n=10):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        for i in range(1, n+1):
            code = f"S{i:03d}"
            name = f"Subject {i}"
            difficulty = random.randint(1, 10)
            cursor.execute("""
                INSERT INTO subjects (code, name, difficulty)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE name=%s, difficulty=%s
            """, (code, name, difficulty, name, difficulty))
        conn.commit()
        print(f"Added {n} subjects.")
    finally:
        cursor.close()
        conn.close()

def add_slots(n=10):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        base_date = datetime.now()
        for i in range(n):
            date = (base_date + timedelta(days=i)).date()
            start_time = f"{9 + i%4}:00:00"  # 9:00, 10:00, 11:00, etc.
            end_time = f"{10 + i%4}:30:00"
            cursor.execute("""
                INSERT INTO slots (date, start_time, end_time)
                VALUES (%s, %s, %s)
            """, (date, start_time, end_time))
        conn.commit()
        print(f"Added {n} slots.")
    finally:
        cursor.close()
        conn.close()

def add_rooms(n=5):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        for i in range(1, n+1):
            name = f"Room {i}"
            capacity = random.randint(10, 30)
            cursor.execute("""
                INSERT INTO rooms (name, capacity)
                VALUES (%s, %s)
                ON DUPLICATE KEY UPDATE capacity=%s
            """, (name, capacity, capacity))
        conn.commit()
        print(f"Added {n} rooms.")
    finally:
        cursor.close()
        conn.close()

if __name__ == "__main__":
    add_students(500)    # 50 students
    add_subjects(10)    # 10 subjects
    add_slots(10)       # 10 exam slots
    add_rooms(25)        # 25 rooms
