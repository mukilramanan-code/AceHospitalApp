from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from app import db, bcrypt, login_manager
from app.models import User, Patient, Doctor, Admin, Appointment, Department, Treatment
from flask_login import login_user, logout_user, login_required, current_user, UserMixin
import re

main = Blueprint('main', __name__)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


@main.route('/')
def home():
    return render_template('home.html')


@main.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        role = request.form['role']
        department_name = request.form.get('department')


        email_pattern = r'^[\w\.-]+@[\w\.-]+\.\w+$'
        if not re.match(email_pattern, email):
            flash("Please enter a valid email address.", "danger")
            return redirect(url_for('main.register'))



        password_pattern = r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[\W_]).{8,}$'
        if not re.match(password_pattern, password):
            flash("Password must be at least 8 characters long and include one uppercase, one lowercase, one number, and one special character.", "danger")
            return redirect(url_for('main.register'))



        existing_user = User.query.filter(
            (User.username == username) | (User.email == email)
        ).first()

        if existing_user:
            flash('Username or email already exists. Please choose another.', 'danger')
            return redirect(url_for('main.register'))

        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        user = User(username=username, email=email, password=hashed_password, role=role)
        db.session.add(user)
        db.session.commit()



        if role.lower() == 'patient':
            patient = Patient(
                name=username,
                email=email,
                age=None,
                gender=None,
                phone=None,
                user_id=user.id
            )
            db.session.add(patient)
            db.session.commit()

        elif role.lower() == 'doctor':
            department = Department.query.filter_by(name=department_name).first()
            if not department and department_name:
                department = Department(name=department_name)
                db.session.add(department)
                db.session.commit()

            doctor = Doctor(
                name=username,
                department_id=department.id if department else None,
                user_id=user.id
            )
            db.session.add(doctor)
            db.session.commit()

        flash('Registration successful! You can now log in.', 'success')
        return redirect(url_for('main.login'))

    return render_template('register.html')


@main.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = User.query.filter_by(email=email).first()
        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user)

            if user.role == 'admin':
                return redirect(url_for('main.admin_dashboard'))
            elif user.role == 'doctor':
                return redirect(url_for('main.doctor_dashboard'))
            else:
                return redirect(url_for('main.patient_dashboard'))
        else:
            flash('Login failed. Check email and password.', 'danger')

    return render_template('login.html')

@main.route('/admin_dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        return redirect(url_for('main.login'))

    doctor = Doctor.query.all()

    patients = Patient.query.all()

    from datetime import datetime
    today = datetime.today().date()

    appointments = []
    for a in Appointment.query.filter_by(status='booked').all():
        try:
            appt_date = datetime.strptime(a.date, "%d/%m/%Y").date()
            if appt_date >= today:
                appointments.append(a)
        except:
            pass

    return render_template(
        'admin_dashboard.html',
        admin=current_user,
        doctor=doctor,
        patients=patients,
        appointments=appointments
    )

@main.route('/doctor_dashboard')
@login_required
def doctor_dashboard():
    if current_user.role != 'doctor':
        return redirect(url_for('main.login'))

    doctor = Doctor.query.filter_by(user_id=current_user.id).first()

    from datetime import datetime
    today = datetime.today().date()

    appointments_raw = Appointment.query.filter_by(
        doctor_id=doctor.id,
        status='booked'   
    ).all()

    appointments = []
    for a in appointments_raw:
        try:
            appt_date = datetime.strptime(a.date, "%d/%m/%Y").date()
            if appt_date >= today:
                appointments.append(a)
        except:
            pass

    assigned_patients = db.session.query(Patient). \
    join(Appointment, Patient.id == Appointment.patient_id). \
    filter(
        Appointment.doctor_id == doctor.id,
        Appointment.status.in_( ['booked', 'Completed'] )
    ). \
    group_by(Patient.id).all()


    return render_template(
        'doctor_dashboard.html',
        doctor=doctor,
        appointments=appointments,
        assigned_patients=assigned_patients
    )

@main.route('/patient_dashboard')
@login_required
def patient_dashboard():

    patient = Patient.query.filter_by(user_id=current_user.id).first()

    if not patient:
        flash("No patient profile found for this user.", "danger")


    from datetime import datetime
    today = datetime.today().date()

    appointments_raw = Appointment.query.filter_by(
        patient_id=patient.id,
        status='booked'   
    ).all()

    appointments = []
    for a in appointments_raw:
        try:
            appt_date = datetime.strptime(a.date, "%d/%m/%Y").date()
            if appt_date >= today:
                appointments.append(a)
        except:
            pass

    departments = Department.query.all()

    return render_template(
        'patient_dashboard.html',
        patient=patient,
        appointments=appointments,
        departments=departments
    )
@main.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('main.login'))

@main.route('/department/<int:id>')
@login_required
def department(id):
    department = Department.query.get_or_404(id)
    doctors = Doctor.query.filter_by(department_id=id).all()
    return render_template('department.html', department=department, doctors=doctors)

@main.route('/edit_patient_profile', methods=['GET', 'POST'])
@main.route('/edit_patient_profile/<int:patient_id>', methods=['GET', 'POST'])
@login_required
def edit_patient_profile(patient_id=None):
    if current_user.role not in ['admin', 'patient']:
        return redirect(url_for('main.login'))

    if current_user.role == 'patient':
        patient = Patient.query.filter_by(user_id=current_user.id).first()

    # If admin logs in → edit selected patient's profile
    else:
        if patient_id is None:
            return "Admin must provide patient_id in URL", 400
        patient = Patient.query.get(patient_id)

    if not patient:
        return "Patient not found", 404

    if request.method == 'POST':
        patient.name = request.form['name']
        patient.age = request.form['age']
        patient.gender = request.form['gender']
        patient.phone = request.form['phone']
        db.session.commit()
        if current_user.role == 'patient':
            return redirect(url_for('main.patient_dashboard'))
        else:
            return redirect(url_for('main.admin_dashboard'))

    return render_template('edit_patient_profile.html', patient=patient)


@main.route('/availability/<int:doctor_id>')
def availability(doctor_id):
    doctor = Doctor.query.get_or_404(doctor_id)

    from datetime import datetime, timedelta

    days = []

    # GET ONLY ACTIVE / BOOKED APPOINTMENTS
    booked_appointments = Appointment.query.filter(
        Appointment.doctor_id == doctor_id,
        Appointment.status.in_(["booked", "completed"])   # Ignore cancelled!
    ).all()

    for i in range(7):
        date = (datetime.now() + timedelta(days=i)).strftime('%d/%m/%Y')

        slots = [
            {'time': '08:00 - 12:00', 'booked': False},
            {'time': '04:00 - 09:00', 'booked': False}
        ]

        for app in booked_appointments:
            if app.date == date:
                for slot in slots:
                    if slot['time'] == app.time:
                        slot['booked'] = True

        days.append({'date': date, 'slots': slots})

    return render_template('doctor_availability.html', doctor=doctor, availability=days)

@main.route('/book/<int:doctor_id>', methods=['POST'])
@login_required
def book_appointment(doctor_id):
    doctor = Doctor.query.get_or_404(doctor_id)
    
    date = request.form['date']
    time = request.form['time']

    patient = Patient.query.filter_by(user_id=current_user.id).first()

    if not patient:
        flash("Patient profile not found!", "danger")
        return redirect(url_for('main.patient_dashboard'))

    existing = Appointment.query.filter_by(
        doctor_id=doctor_id,
        date=date,
        time=time,
        status="booked"
    ).first()

    if existing:
        return redirect(url_for('main.availability', doctor_id=doctor_id))

    appointment = Appointment(
        doctor_id=doctor.id,
        patient_id=patient.id,
        date=date,
        time=time,
        status='booked'   # ✔ MOST IMPORTANT LINE
    )

    db.session.add(appointment)
    db.session.commit()

    return redirect(url_for('main.patient_dashboard'))


@main.route('/cancel/<int:appt_id>', methods=['POST', 'GET'])
@login_required
def cancel_appointment(appt_id):
    appt = Appointment.query.get_or_404(appt_id)

    # Security check (optional but recommended)
    if current_user.role == "patient" and appt.patient.user_id != current_user.id:
        flash("You cannot cancel this appointment.", "danger")
        return redirect(url_for('main.patient_dashboard'))

    if current_user.role == "doctor" and appt.doctor.user_id != current_user.id:
        flash("You cannot cancel this appointment.", "danger")
        return redirect(url_for('main.doctor_dashboard'))

    appt.status = "cancelled"
    db.session.commit()


    if current_user.role == "patient":
        return redirect(url_for('main.patient_dashboard'))
    else:
        return redirect(url_for('main.doctor_dashboard'))

@main.route('/treatment/<int:appt_id>', methods=['GET', 'POST'])
def treatment_form(appt_id):
    appointment = Appointment.query.get_or_404(appt_id)
    patient = Patient.query.get(appointment.patient_id)

    if request.method == 'POST':
        new_treatment = Treatment(
            appointment_id = appt_id,
            patient_id = appointment.patient_id,
            visit_type = request.form.get('visit_type'),
            tests_done = request.form.get('tests_done'),
            diagnosis = request.form.get('diagnosis'),
            prescription = request.form.get('prescription')
        )

        db.session.add(new_treatment)

        # mark appointment as completed
        appointment.status = "Completed"
        db.session.commit()

        return redirect(url_for('main.doctor_dashboard', doctor_id=appointment.doctor_id))

    return render_template(
        'treatment_form.html',
        appointment=appointment,
        patient=patient
    )




@main.route('/patient_history/<int:patient_id>')
@login_required
def patient_history(patient_id):
    patient = Patient.query.get_or_404(patient_id)

    user_role = current_user.role  

    if user_role == 'patient':
        logged_in_patient = Patient.query.filter_by(user_id=current_user.id).first()
        if logged_in_patient.id != patient_id:
            flash("Unauthorized access!", "danger")
            return redirect(url_for('patient_dashboard'))

    treatments = Treatment.query.filter_by(patient_id=patient_id).order_by(Treatment.id.desc()).all()
    doctor = None
    department = None
    if treatments:
        appointment = Appointment.query.get(treatments[0].appointment_id)
        if appointment:
            doctor = Doctor.query.get(appointment.doctor_id)
            if doctor:
                department = Department.query.get(doctor.department_id)

    return render_template(
        'patient_history.html',
        patient=patient,
        doctor=doctor,
        department=department,
        treatments=treatments
    )


@main.route('/delete_doctor/<int:doctor_id>', methods=['POST'])
def delete_doctor(doctor_id):
    doctor = Doctor.query.get_or_404(doctor_id)
    user = User.query.get(doctor.user_id)
    appointments = Appointment.query.filter_by(doctor_id=doctor.id).all()
    for appt in appointments:
        db.session.delete(appt)
    db.session.delete(doctor)
    if user:
        db.session.delete(user)
    db.session.commit()
    return redirect(url_for('main.admin_dashboard'))

@main.route('/delete_patient/<int:patient_id>', methods=['POST'])
def delete_patient(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    user = User.query.get(patient.user_id)
    appointments = Appointment.query.filter_by(patient_id=patient.id).all()
    for appt in appointments:
        db.session.delete(appt)
    treatments = Treatment.query.filter_by(patient_id=patient.id).all()
    for tr in treatments:
        db.session.delete(tr)
    db.session.delete(patient)
    if user:
        db.session.delete(user)
    db.session.commit()
    return redirect(url_for('main.admin_dashboard'))


@main.route('/edit_doctor/<int:doctor_id>', methods=['GET', 'POST'])
@login_required
def edit_doctor(doctor_id):
    doctor = Doctor.query.get_or_404(doctor_id)

    
    if request.method == 'POST':
        doctor.name = request.form.get('name')
        doctor.phone = request.form.get('phone')
        doctor.experience = request.form.get('experience')
        doctor.department_id = request.form.get('department_id')

        db.session.commit()
        return redirect(url_for('main.doctor_dashboard'))

    departments = Department.query.all()
    return render_template('edit_doctor.html', doctor=doctor, departments=departments)


@main.route('/doctor_appointments_data')
@login_required
def doctor_appointments_data():
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()

    appointments = (
        Appointment.query.filter_by(
            doctor_id=doctor.id,
            status='booked'
        )
        .order_by(Appointment.id.desc())
        .all()
    )

    data = []
    for a in appointments:
        data.append({
            "id": a.id,
            "patient_name": a.patient.name,
            "date": a.date,
            "time": a.time,
            "update_url": url_for('main.treatment_form', appt_id=a.id),
            "cancel_url": url_for('main.cancel_appointment', appt_id=a.id)
        })

    return jsonify(data)

@main.route('/assigned_patients_data')
@login_required
def assigned_patients_data():
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()

    patients = (
        db.session.query(Patient)
        .join(Appointment, Patient.id == Appointment.patient_id)
        .filter(
            Appointment.doctor_id == doctor.id,
            Appointment.status.in_(["booked", "completed"])
        )
        .group_by(Patient.id)
        .all()
    )

    data = [
        {
            "id": p.id,
            "name": p.name,
            "history_url": url_for('main.patient_history', patient_id=p.id)
        }
        for p in patients
    ]

    return jsonify(data)


