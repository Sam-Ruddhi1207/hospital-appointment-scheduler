import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from dotenv import load_dotenv
from db import get_db_connection

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "fallback_secret_key")

TIME_SLOTS = ["09:00 AM", "10:00 AM", "11:00 AM", "02:00 PM", "03:00 PM", "04:00 PM"]


def create_default_admin():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE role = 'admin'")
    if not cursor.fetchone():
        hashed = generate_password_hash("admin123")
        cursor.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'admin')",
            ("System Admin", "admin@hospital.com", hashed)
        )
        conn.commit()
    cursor.close()
    conn.close()


@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for(f"{session['role']}_dashboard"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form["full_name"]
        email = request.form["email"]
        password = generate_password_hash(request.form["password"])
        age = request.form["age"]
        gender = request.form["gender"]
        phone = request.form["phone"]

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'patient')",
                (full_name, email, password)
            )
            user_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO patients (user_id, age, gender, phone) VALUES (%s, %s, %s, %s)",
                (user_id, age, gender, phone)
            )
            conn.commit()
            flash("Registration successful! Please log in.", "success")
            return redirect(url_for("login"))
        except mysql.connector.IntegrityError:
            conn.rollback()
            flash("Email is already registered.", "danger")
        finally:
            cursor.close()
            conn.close()
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["user_id"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            return redirect(url_for(f"{user['role']}_dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# --- ADMIN ROUTES ---
@app.route("/admin/dashboard")
def admin_dashboard():
    if session.get("role") != "admin":
        return redirect(url_for("login"))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT d.doctor_id, u.full_name, u.email, d.specialization, d.consultation_fee, d.available_days
        FROM doctors d JOIN users u ON d.user_id = u.user_id
    """)
    doctors = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("admin_dashboard.html", doctors=doctors)


@app.route("/admin/add_doctor", methods=["POST"])
def add_doctor():
    if session.get("role") != "admin":
        return redirect(url_for("login"))
    full_name = request.form["full_name"]
    email = request.form["email"]
    password = generate_password_hash(request.form["password"])
    specialization = request.form["specialization"]
    fee = request.form["consultation_fee"]
    days = request.form["available_days"]

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'doctor')",
            (full_name, email, password)
        )
        user_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO doctors (user_id, specialization, consultation_fee, available_days) VALUES (%s, %s, %s, %s)",
            (user_id, specialization, fee, days)
        )
        conn.commit()
        flash("Doctor added successfully!", "success")
    except mysql.connector.IntegrityError:
        conn.rollback()
        flash("Doctor email already exists.", "danger")
    finally:
        cursor.close()
        conn.close()
    return redirect(url_for("admin_dashboard"))


# --- PATIENT ROUTES ---
@app.route("/patient/dashboard")
def patient_dashboard():
    if session.get("role") != "patient":
        return redirect(url_for("login"))
    spec_filter = request.args.get("specialization", "")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if spec_filter:
        cursor.execute("""
            SELECT d.doctor_id, u.full_name, d.specialization, d.consultation_fee, d.available_days
            FROM doctors d JOIN users u ON d.user_id = u.user_id
            WHERE d.specialization LIKE %s
        """, (f"%{spec_filter}%",))
    else:
        cursor.execute("""
            SELECT d.doctor_id, u.full_name, d.specialization, d.consultation_fee, d.available_days
            FROM doctors d JOIN users u ON d.user_id = u.user_id
        """)
    doctors = cursor.fetchall()

    cursor.execute("SELECT patient_id FROM patients WHERE user_id = %s", (session["user_id"],))
    patient = cursor.fetchone()

    cursor.execute("""
        SELECT a.appointment_id, u.full_name AS doctor_name, d.specialization,
               a.appointment_date, a.time_slot, a.status, m.diagnosis, m.prescription
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.doctor_id
        JOIN users u ON d.user_id = u.user_id
        LEFT JOIN medical_records m ON a.appointment_id = m.appointment_id
        WHERE a.patient_id = %s
        ORDER BY a.appointment_date DESC
    """, (patient["patient_id"],))
    appointments = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template("patient_dashboard.html", doctors=doctors, appointments=appointments, time_slots=TIME_SLOTS)


@app.route("/patient/book", methods=["POST"])
def book_appointment():
    if session.get("role") != "patient":
        return redirect(url_for("login"))
    doctor_id = request.form["doctor_id"]
    appointment_date = request.form["appointment_date"]
    time_slot = request.form["time_slot"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT patient_id FROM patients WHERE user_id = %s", (session["user_id"],))
    patient = cursor.fetchone()

    try:
        cursor.execute("""
            INSERT INTO appointments (patient_id, doctor_id, appointment_date, time_slot, status)
            VALUES (%s, %s, %s, %s, 'Scheduled')
        """, (patient["patient_id"], doctor_id, appointment_date, time_slot))
        conn.commit()
        flash("Appointment booked successfully!", "success")
    except mysql.connector.IntegrityError:
        conn.rollback()
        flash("This time slot is already booked for the selected doctor. Please choose another.", "danger")
    finally:
        cursor.close()
        conn.close()
    return redirect(url_for("patient_dashboard"))


@app.route("/patient/cancel/<int:appointment_id>", methods=["POST"])
def cancel_appointment(appointment_id):
    if session.get("role") != "patient":
        return redirect(url_for("login"))
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM appointments WHERE appointment_id = %s AND status = 'Scheduled'", (appointment_id,))
    conn.commit()
    cursor.close()
    conn.close()
    flash("Appointment cancelled and slot released.", "info")
    return redirect(url_for("patient_dashboard"))


# --- DOCTOR ROUTES ---
@app.route("/doctor/dashboard")
def doctor_dashboard():
    if session.get("role") != "doctor":
        return redirect(url_for("login"))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT doctor_id FROM doctors WHERE user_id = %s", (session["user_id"],))
    doctor = cursor.fetchone()

    cursor.execute("""
        SELECT a.appointment_id, u.full_name AS patient_name, p.age, p.gender, p.phone,
               a.appointment_date, a.time_slot, a.status
        FROM appointments a
        JOIN patients p ON a.patient_id = p.patient_id
        JOIN users u ON p.user_id = u.user_id
        WHERE a.doctor_id = %s
        ORDER BY a.appointment_date ASC, a.time_slot ASC
    """, (doctor["doctor_id"],))
    appointments = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("doctor_dashboard.html", appointments=appointments)


@app.route("/doctor/complete/<int:appointment_id>", methods=["POST"])
def complete_appointment(appointment_id):
    if session.get("role") != "doctor":
        return redirect(url_for("login"))
    diagnosis = request.form["diagnosis"]
    prescription = request.form["prescription"]

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO medical_records (appointment_id, diagnosis, prescription) VALUES (%s, %s, %s)",
            (appointment_id, diagnosis, prescription)
        )
        cursor.execute("UPDATE appointments SET status = 'Completed' WHERE appointment_id = %s", (appointment_id,))
        conn.commit()
        flash("Consultation completed and prescription saved.", "success")
    except Exception:
        conn.rollback()
        flash("Error saving medical record.", "danger")
    finally:
        cursor.close()
        conn.close()
    return redirect(url_for("doctor_dashboard"))


if __name__ == "__main__":
    create_default_admin()
    app.run(debug=True)
