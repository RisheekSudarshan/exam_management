import mysql.connector
import random

# Connect to DB
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="password",
    database="smart_exam"
)
cur = conn.cursor(dictionary=True)

# Fetch all exams
cur.execute("SELECT subject, date FROM exams")
exams = cur.fetchall()
cur.execute("drop table  IF EXISTS seating")
cur.execute("""CREATE TABLE IF NOT EXISTS seating (
            regno VARCHAR(20),
            subject VARCHAR(20),
            seat_no VARCHAR(10),
            room VARCHAR(10)
        )""")

for exam in exams:
    subject = exam['subject']
    print(f"\nAllocating seats for {subject} ({exam['date']})")

    # Get all students registered for this subject
    cur.execute("SELECT regno FROM student_subjects WHERE subject=%s", (subject,))
    students = [row['regno'] for row in cur.fetchall()]

    if not students:
        print(f"⚠ No students registered for {subject}")
        continue

    random.shuffle(students)  # randomize seating

    # Get classrooms
    cur.execute("SELECT room_no, capacity FROM classrooms ORDER BY room_no")
    classrooms = cur.fetchall()

    seat_counter = 1
    student_index = 0

    for room in classrooms:
        room_no = room['room_no']
        capacity = room['capacity']

        for i in range(capacity):
            if student_index >= len(students):
                break

            regno = students[student_index]
            seat_no = f"Seat-{seat_counter}"

            # Insert into seating table
            cur.execute("""
                INSERT INTO seating (regno, subject, seat_no, room)
                VALUES (%s, %s, %s, %s)
            """, (regno, subject, seat_no, room_no))

            print(f"Assigned {regno} → {subject} → {room_no} → {seat_no}")

            student_index += 1
            seat_counter += 1

        if student_index >= len(students):
            break

    conn.commit()

cur.close()
conn.close()

print("\n✅ Auto Seating Allocation Completed!")