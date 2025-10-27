import mysql.connector

# connect to MySQL
conn = mysql.connector.connect(
    host="localhost",      # or "127.0.0.1"
    user="root",           # replace with your MySQL username
    password="root",  # replace with your MySQL root password
    database="smart_exam"  # the DB we created earlier
)

if conn.is_connected():
    print("✅ Successfully connected to MySQL")
else:
    print(" X Successfully not connected")

cursor = conn.cursor()
cursor.execute("SHOW TABLES;")

print("📋 Tables in smart_exam DB:")
for table in cursor:
    print(table)

conn.close()