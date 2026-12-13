from flask import Flask, render_template, request, redirect, session
from werkzeug.security import generate_password_hash, check_password_hash
import os
from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import DictCursor

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-only-change-this-key')


# DATABASE CONNECTION
def get_db():
    database_url = os.environ.get('DATABASE_URL')
    if not database_url:
        raise RuntimeError('DATABASE_URL is not set. Add it to your .env file or hosting environment.')
    return psycopg2.connect(database_url, cursor_factory=DictCursor)


# CREATE DATABASE TABLES
def init_db():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS alumni (
            id SERIAL PRIMARY KEY,
            fullname TEXT NOT NULL,
            usn TEXT NOT NULL,
            branch TEXT NOT NULL,
            graduation_year INTEGER NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            company TEXT,
            position TEXT,
            password TEXT
        )
    ''')

    cursor.execute("ALTER TABLE alumni ADD COLUMN IF NOT EXISTS password TEXT")

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS placements (
            id SERIAL PRIMARY KEY,
            company TEXT NOT NULL,
            job_role TEXT NOT NULL,
            location TEXT NOT NULL,
            salary TEXT,
            eligibility TEXT,
            description TEXT
        )
    ''')

    # APPLICATIONS TABLE
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS applications (
            id SERIAL PRIMARY KEY,
            alumni_id INTEGER NOT NULL,
            placement_id INTEGER NOT NULL,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'Applied',
            UNIQUE(alumni_id, placement_id)
        )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS events (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        event_date TEXT,
        location TEXT
    )
''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS announcements (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')
    conn.commit()
    conn.close()


# HOME PAGE
@app.route('/')
def home():
    return render_template('index.html')


# ALUMNI REGISTRATION
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        fullname = request.form['fullname']
        usn = request.form['usn']
        branch = request.form['branch']
        graduation_year = request.form['graduation_year']
        email = request.form['email']
        phone = request.form['phone']
        company = request.form.get('company', '')
        position = request.form.get('position', '')
        password = request.form['password']

        hashed_password = generate_password_hash(password)

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute('''
            INSERT INTO alumni
            (fullname, usn, branch, graduation_year,
             email, phone, company, position, password)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ''', (
            fullname, usn, branch, graduation_year,
            email, phone, company, position, hashed_password
        ))

        conn.commit()
        conn.close()

        return "Registration Successful! Alumni details saved. <a href='/login'>Login here</a>"

    return render_template('register.html')


# ALUMNI LOGIN
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            'SELECT * FROM alumni WHERE email = %s', (email,)
        )
        user = cursor.fetchone()

        conn.close()

        if user and user['password'] and check_password_hash(
            user['password'], password
        ):
            session['user_id'] = user['id']
            session['user_name'] = user['fullname']
            return redirect('/alumni')

        return "Invalid email or password. <a href='/login'>Try again</a>"

    return render_template('login.html')


# ALUMNI DIRECTORY
@app.route('/alumni')
def alumni():
    if 'user_id' not in session:
        return redirect('/login')

    search = request.args.get('search', '')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT * FROM alumni
        WHERE fullname LIKE %s
        OR usn LIKE %s
        OR branch LIKE %s
        OR company LIKE %s
    ''', tuple(['%' + search + '%'] * 4))

    alumni_list = cursor.fetchall()
    conn.close()

    return render_template(
        'alumni.html',
        alumni_list=alumni_list
    )


# ALUMNI LOGOUT
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')


# ADMIN LOGIN

@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password'].strip()

        admin_username = os.environ.get('ADMIN_USERNAME')
        admin_password = os.environ.get('ADMIN_PASSWORD')

        if username == admin_username and password == admin_password:
            session['admin'] = True
            return redirect('/admin/dashboard')

        return "Invalid Admin Username or Password"

    return render_template('admin.html')



# ADMIN DASHBOARD
@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM alumni')
    alumni = cursor.fetchall()

    cursor.execute('SELECT COUNT(*) FROM alumni')
    total_alumni = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM placements')
    total_placements = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM applications')
    total_applications = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM applications
        WHERE status = 'Selected'
    """)
    selected_candidates = cursor.fetchone()[0]

    conn.close()

    return render_template(
        'admin_dashboard.html',
        alumni=alumni,
        total_alumni=total_alumni,
        total_placements=total_placements,
        total_applications=total_applications,
        selected_candidates=selected_candidates
    )


# ADMIN LOGOUT
@app.route('/admin/logout')
def admin_logout():
    session.pop('admin', None)
    return redirect('/admin')


# EDIT ALUMNI
@app.route('/admin/edit/<int:id>', methods=['GET', 'POST'])
def edit_alumni(id):
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    if request.method == 'POST':
        cursor.execute('''
            UPDATE alumni
            SET fullname=%s, usn=%s, branch=%s,
                graduation_year=%s, email=%s, phone=%s,
                company=%s, position=%s
            WHERE id=%s
        ''', (
            request.form['fullname'],
            request.form['usn'],
            request.form['branch'],
            request.form['graduation_year'],
            request.form['email'],
            request.form['phone'],
            request.form.get('company', ''),
            request.form.get('position', ''),
            id
        ))

        conn.commit()
        conn.close()

        return redirect('/admin/dashboard')

    cursor.execute(
        'SELECT * FROM alumni WHERE id=%s', (id,)
    )
    alumni = cursor.fetchone()

    conn.close()

    if alumni is None:
        return "Alumni record not found"

    return render_template(
        'edit_alumni.html',
        alumni=alumni
    )


# DELETE ALUMNI
@app.route('/admin/delete/<int:id>', methods=['POST'])
def delete_alumni(id):
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        'DELETE FROM alumni WHERE id=%s', (id,)
    )

    conn.commit()
    conn.close()

    return redirect('/admin/dashboard')


# ADD PLACEMENT
@app.route('/admin/add_placement', methods=['GET', 'POST'])
def add_placement():
    if not session.get('admin'):
        return redirect('/admin')

    if request.method == 'POST':
        company = request.form['company']
        job_role = request.form['job_role']
        location = request.form['location']
        salary = request.form.get('salary', '')
        eligibility = request.form.get('eligibility', '')
        description = request.form.get('description', '')

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute('''
            INSERT INTO placements
            (company, job_role, location, salary,
             eligibility, description)
            VALUES (%s, %s, %s, %s, %s, %s)
        ''', (
            company, job_role, location,
            salary, eligibility, description
        ))

        conn.commit()
        conn.close()

        return redirect('/admin/placements')

    return render_template('add_placement.html')


# VIEW PLACEMENTS - ADMIN
@app.route('/admin/placements')
def admin_placements():
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        'SELECT * FROM placements ORDER BY id DESC'
    )
    placements = cursor.fetchall()

    conn.close()

    return render_template(
        'admin_placements.html',
        placements=placements
    )
@app.route('/admin/edit_placement/<int:placement_id>', methods=['GET', 'POST'])
def edit_placement(placement_id):
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    if request.method == 'POST':
        company = request.form['company']
        job_role = request.form['job_role']
        location = request.form['location']
        salary = request.form['salary']
        eligibility = request.form['eligibility']
        description = request.form['description']

        cursor.execute('''
            UPDATE placements
            SET company = %s,
                job_role = %s,
                location = %s,
                salary = %s,
                eligibility = %s,
                description = %s
            WHERE id = %s
        ''', (
            company, job_role, location,
            salary, eligibility, description,
            placement_id
        ))

        conn.commit()
        conn.close()

        return redirect('/admin/placements')

    cursor.execute(
        'SELECT * FROM placements WHERE id = %s',
        (placement_id,)
    )

    placement = cursor.fetchone()
    conn.close()

    if placement is None:
        return "Placement not found"

    return render_template(
        'edit_placement.html',
        placement=placement
    )

@app.route('/admin/delete_placement/<int:placement_id>', methods=['POST'])
def delete_placement(placement_id):
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        'DELETE FROM placements WHERE id = %s',
        (placement_id,)
    )

    conn.commit()
    conn.close()

    return redirect('/admin/placements')

# ALUMNI PLACEMENT PORTAL
@app.route('/placements')
def placements():
    if 'user_id' not in session:
        return redirect('/login')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        'SELECT * FROM placements ORDER BY id DESC'
    )
    placement_list = cursor.fetchall()

    conn.close()

    return render_template(
        'placements.html',
        placement_list=placement_list
    )

# APPLY FOR PLACEMENT
@app.route('/apply/<int:placement_id>', methods=['POST'])
def apply_placement(placement_id):
    if 'user_id' not in session:
        return redirect('/login')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        'SELECT id FROM placements WHERE id=%s',
        (placement_id,)
    )
    placement = cursor.fetchone()

    if placement is None:
        conn.close()
        return "Placement not found"

    try:
        cursor.execute('''
            INSERT INTO applications (alumni_id, placement_id)
            VALUES (%s, %s)
        ''', (session['user_id'], placement_id))

        conn.commit()
        message = "Application submitted successfully!"

    except psycopg2.IntegrityError:
        conn.rollback()
        message = "You have already applied for this placement."

    conn.close()

    return message + " <a href='/placements'>Back to Placements</a>"

# ADMIN VIEW APPLICATIONS
@app.route('/admin/applications')
def admin_applications():
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT
            applications.id,
            alumni.fullname,
            alumni.usn,
            alumni.email,
            placements.company,
            placements.job_role,
            applications.applied_at,
            applications.status
        FROM applications
        JOIN alumni
            ON applications.alumni_id = alumni.id
        JOIN placements
            ON applications.placement_id = placements.id
        ORDER BY applications.id DESC
    ''')

    applications = cursor.fetchall()
    conn.close()

    return render_template(
        'admin_applications.html',
        applications=applications
    )

# UPDATE APPLICATION STATUS
@app.route('/admin/update_status/<int:application_id>', methods=['POST'])
def update_application_status(application_id):
    if not session.get('admin'):
        return redirect('/admin')

    status = request.form['status']

    allowed_statuses = [
        'Applied',
        'Shortlisted',
        'Rejected',
        'Selected'
    ]

    if status not in allowed_statuses:
        return "Invalid application status"

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        UPDATE applications
        SET status = %s
        WHERE id = %s
    ''', (status, application_id))

    conn.commit()
    conn.close()

    return redirect('/admin/applications')

# MY APPLICATION STATUS
@app.route('/my_applications')
def my_applications():
    if 'user_id' not in session:
        return redirect('/login')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT
            applications.id,
            placements.company,
            placements.job_role,
            placements.location,
            applications.applied_at,
            applications.status
        FROM applications
        JOIN placements
            ON applications.placement_id = placements.id
        WHERE applications.alumni_id = %s
        ORDER BY applications.id DESC
    ''', (session['user_id'],))

    my_application_list = cursor.fetchall()
    conn.close()

    return render_template(
        'my_applications.html',
        my_application_list=my_application_list
    )

@app.route('/events')
def events():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM events ORDER BY event_date')
    events = cursor.fetchall()

    conn.close()

    return render_template('events.html', events=events)

@app.route('/admin/add_event', methods=['GET', 'POST'])
def add_event():
    if not session.get('admin'):
        return redirect('/admin')

    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        event_date = request.form['event_date']
        location = request.form['location']

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute('''
            INSERT INTO events (title, description, event_date, location)
            VALUES (%s, %s, %s, %s)
        ''', (title, description, event_date, location))

        conn.commit()
        conn.close()

        return redirect('/admin/events')

    return render_template('add_event.html')

@app.route('/admin/events')
def admin_events():
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM events ORDER BY event_date')
    events = cursor.fetchall()

    conn.close()

    return render_template('admin_events.html', events=events)

@app.route('/admin/edit_event/<int:event_id>', methods=['GET', 'POST'])
def edit_event(event_id):
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        event_date = request.form['event_date']
        location = request.form['location']

        cursor.execute('''
            UPDATE events
            SET title=%s, description=%s, event_date=%s, location=%s
            WHERE id=%s
        ''', (title, description, event_date, location, event_id))

        conn.commit()
        conn.close()

        return redirect('/admin/events')

    cursor.execute('SELECT * FROM events WHERE id=%s', (event_id,))
    event = cursor.fetchone()

    conn.close()

    return render_template('edit_event.html', event=event)

@app.route('/admin/delete_event/<int:event_id>', methods=['POST'])
def delete_event(event_id):
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('DELETE FROM events WHERE id=%s', (event_id,))

    conn.commit()
    conn.close()

    return redirect('/admin/events')

@app.route('/admin/add_announcement', methods=['GET', 'POST'])
def add_announcement():
    if not session.get('admin'):
        return redirect('/admin')

    if request.method == 'POST':
        title = request.form['title']
        content = request.form['content']

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute('''
            INSERT INTO announcements (title, content)
            VALUES (%s, %s)
        ''', (title, content))

        conn.commit()
        conn.close()

        return redirect('/admin/announcements')

    return render_template('add_announcement.html')

@app.route('/admin/announcements')
def admin_announcements():
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM announcements ORDER BY created_at DESC')
    announcements = cursor.fetchall()

    conn.close()

    return render_template(
        'admin_announcements.html',
        announcements=announcements
    )

@app.route('/announcements')
def announcements():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM announcements ORDER BY created_at DESC')
    announcements = cursor.fetchall()

    conn.close()

    return render_template(
        'announcements.html',
        announcements=announcements
    )
@app.route('/admin/edit_announcement/<int:announcement_id>', methods=['GET', 'POST'])
def edit_announcement(announcement_id):
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    if request.method == 'POST':
        title = request.form['title']
        content = request.form['content']

        cursor.execute('''
            UPDATE announcements
            SET title=%s, content=%s
            WHERE id=%s
        ''', (title, content, announcement_id))

        conn.commit()
        conn.close()

        return redirect('/admin/announcements')

    cursor.execute(
        'SELECT * FROM announcements WHERE id=%s',
        (announcement_id,)
    )
    announcement = cursor.fetchone()

    conn.close()

    return render_template(
        'edit_announcement.html',
        announcement=announcement
    )

@app.route('/admin/delete_announcement/<int:announcement_id>', methods=['POST'])
def delete_announcement(announcement_id):
    if not session.get('admin'):
        return redirect('/admin')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        'DELETE FROM announcements WHERE id=%s',
        (announcement_id,)
    )

    conn.commit()
    conn.close()

    return redirect('/admin/announcements')

init_db()

if __name__ == '__main__':
    app.run(debug=True)
