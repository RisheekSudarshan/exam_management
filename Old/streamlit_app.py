import streamlit as st
import mysql.connector
import pandas as pd

# Database connection details
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'password',
    'database': 'smart_exam'
}

def get_connection():
    return mysql.connector.connect(**DB_CONFIG)

def fetch_table(table_name):
    conn = get_connection()
    df = pd.read_sql(f"SELECT * FROM {table_name}", conn)
    conn.close()
    return df

def update_table(table_name, df):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(f"DELETE FROM {table_name}")
    for _, row in df.iterrows():
        cols = ','.join(df.columns)
        vals = ','.join(['%s'] * len(df.columns))
        cur.execute(f"INSERT INTO {table_name} ({cols}) VALUES ({vals})", tuple(row))
    conn.commit()
    cur.close()
    conn.close()

def fetch_allocation(regno):
    conn = get_connection()
    query = "SELECT * FROM seating WHERE regno = %s"
    df = pd.read_sql(query, conn, params=(regno,))
    conn.close()
    return df

st.title("Smart Exam Seating & Admin Portal")

login_type = st.sidebar.selectbox("Login as", ["User", "Admin"])

if login_type == "Admin":
    st.header("Admin Dashboard")
    st.write("Edit tables and view allocations.")
    table = st.selectbox("Select table to edit", ["students", "exams", "classrooms", "student_subjects", "seating"])
    df = fetch_table(table)
    edited_df = st.data_editor(df, num_rows="dynamic")
    if st.button("Save Changes"):
        update_table(table, edited_df)
        st.success("Table updated!")
    if st.button("View All Allocations"):
        alloc_df = fetch_table("seating")
        st.dataframe(alloc_df)

elif login_type == "User":
    st.header("Student Allocation Lookup")
    regno = st.text_input("Enter Registration Number")
    if regno:
        alloc_df = fetch_allocation(regno)
        if not alloc_df.empty:
            st.dataframe(alloc_df)
        else:
            st.warning("No allocation found for this registration number.")
