from flask import Flask, render_template, redirect, url_for, request, session
import random
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from itsdangerous import URLSafeTimedSerializer, SignatureExpired
from database import db
import bcrypt

app = Flask(__name__)
app.secret_key = 'notes@22'

s = URLSafeTimedSerializer(app.secret_key)

SMTP_EMAIL = "shmithakoreboina@gmail.com"
SMTP_PASSWORD = "qcjn zguw bjlm pdud"
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587


def send_email(subject, receiver_email, body):
    try:
        msg = MIMEMultipart()
        msg["From"] = SMTP_EMAIL
        msg["To"] = receiver_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(SMTP_EMAIL, SMTP_PASSWORD)
        server.sendmail(SMTP_EMAIL, receiver_email, msg.as_string())
        server.quit()
        return True
    except Exception as e:
        print("Email Error:", e)
        return False


def generate_otp():
    return str(random.randint(100000, 999999))


# FIXED FUNCTION (no variable changes)
def send_otp_email(name, email, otp):
    subject = "OTP for Verification"
    body = f"Hello {name}!\nYour OTP is: {otp}"
    return send_email(subject, email, body)


@app.route('/')
def home():
    return render_template('home.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']

        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

        cursor = db.cursor()
        cursor.execute("SELECT username FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()
        if user:
            return render_template('register.html', info='Email already registered')

        cursor.execute("INSERT INTO users (username, email, password) VALUES (%s, %s, %s)",
                       (name, email, hashed_password))
        db.commit()
        return redirect(url_for('login'))

    return render_template("register.html")


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        cursor = db.cursor()
        cursor.execute("SELECT id,username,password FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()

        if user and bcrypt.checkpw(password.encode('utf-8'), user[2].encode('utf-8')):
            session['uname'] = user[1]
            session['user_id'] = user[0]
            session['otp'] = generate_otp()

            if send_otp_email(session['uname'], email, session['otp']):
                return redirect('otpverify')
            else:
                return render_template('login.html', error='Failed to send OTP.')

        else:
            return render_template('login.html', error='Invalid credentials.')

    return render_template('login.html')


@app.route('/forgotpassword', methods=['GET', 'POST'])
def forgotpassword():
    if request.method == 'POST':
        email = request.form.get('email')

        cursor = db.cursor()
        cursor.execute("SELECT username FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()

        if user:
            session['email'] = email
            token = s.dumps(email, salt='password-reset-salt')
            reset_url = url_for('resetpassword', token=token, _external=True)

            subject = "Password Reset Request"
            body = f"Click this link to reset your password:\n{reset_url}\n\nThis link expires in 10 minutes."
            send_email(subject, email, body)

            return render_template('forgotpassword.html', info="Link sent to your email, please check")

        return render_template('forgotpassword.html', info='Email is not registered')

    return render_template('forgotpassword.html')


@app.route('/resetpassword/<token>', methods=['GET', 'POST'])
def resetpassword(token):
    try:
        email = s.loads(token, salt='password-reset-salt', max_age=600)
    except SignatureExpired:
        return render_template('forgotpassword.html', info="Token expired. Request a new link.")

    if request.method == 'POST':
        newpassword = request.form["new_password"]
        confirmpassword = request.form['confirm_password']

        if newpassword == confirmpassword:
            hashed_password = bcrypt.hashpw(newpassword.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

            cursor = db.cursor()
            cursor.execute("UPDATE users SET password=%s WHERE email=%s", (hashed_password, email))
            db.commit()

            return redirect(url_for('login'))

        else:
            return render_template('resetpassword.html', info='Passwords do not match')

    return render_template('resetpassword.html')


@app.route('/otpverify', methods=['GET', 'POST'])
def otpverify():
    if request.method == 'POST':
        otp = request.form['otp']
        if otp == session.get('otp'):
            session['Verified Login'] = True
            return redirect('/dashboard')
        else:
            return render_template('otpverify.html', info='OTP is invalid')

    return render_template('otpverify.html')


@app.route('/dashboard')
def dashboard():
    if 'Verified Login' in session and 'user_id' in session:
        user_id = session['user_id']
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM notes WHERE user_id=%s ORDER BY created_at DESC", (user_id,))
        notes = cursor.fetchall()
        cursor.close()
        print(notes)

        return render_template('dashboard.html', username=session['uname'], notes=notes)

    return redirect(url_for('login'))


@app.route('/createnote', methods=['POST'])
def create_note():
    if 'user_id' in session:
        content = request.form.get('content')
        cursor = db.cursor()
        cursor.execute("INSERT INTO notes (user_id, content) VALUES (%s, %s)", (session['user_id'], content))
        db.commit()
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/deletenote/<int:note_id>')
def delete_note(note_id):
    if 'user_id' in session:
        cursor = db.cursor()
        cursor.execute("DELETE FROM notes WHERE id=%s AND user_id=%s", (note_id, session['user_id']))
        db.commit()
    return redirect(url_for('dashboard'))


@app.route('/editnote/<int:note_id>', methods=['GET', 'POST'])
def edit_note(note_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    cursor = db.cursor(dictionary=True)

    # If form submitted, update note
    if request.method == 'POST':
        new_content = request.form.get('content')
        cursor.execute(
            "UPDATE notes SET content=%s WHERE id=%s AND user_id=%s",
            (new_content, note_id, session['user_id'])
        )
        db.commit()
        return redirect(url_for('dashboard'))

    # Get the note for editing
    cursor.execute(
        "SELECT * FROM notes WHERE id=%s AND user_id=%s",
        (note_id, session['user_id'])
    )
    note = cursor.fetchone()
    cursor.close()

    if note:
        return render_template('editnote.html', note=note)

    return redirect(url_for('dashboard'))


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/contact')
def contact():
    return render_template('contact.html')


if __name__ == "__main__":
    app.run(debug=True)