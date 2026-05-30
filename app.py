from flask import Flask, render_template, request, redirect, url_for
import sqlite3
from pathlib import Path
import os
from dotenv import load_dotenv
from groq import Groq
import resend
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime
import atexit

load_dotenv()

app = Flask(__name__)
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "learnloop.db"

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
resend.api_key = os.getenv("RESEND_API_KEY")

# ─── DATABASE ───────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            goal TEXT NOT NULL,
            days INTEGER NOT NULL,
            minutes INTEGER NOT NULL,
            remind_time TEXT NOT NULL DEFAULT '08:00',
            current_day INTEGER NOT NULL DEFAULT 1,
            last_reminded TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            day_number INTEGER NOT NULL,
            content TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

def get_users():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, name, email, goal, days, minutes, remind_time, current_day FROM users ORDER BY id DESC")
    users = c.fetchall()
    conn.close()
    return users

# ─── AI LESSON ───────────────────────────────────────────────
def generate_lesson(name, goal, day, total_days, minutes):
    prompt = f"""You are LearnLoop, an AI that creates sharp personalized lessons.

Student: {name}
Topic: {goal}
Day: {day} of {total_days}
Time available: {minutes} minutes

Create Day {day} lesson. Format it EXACTLY like this:

TITLE: (punchy specific title)

DEFINITION: (clear definition in 2-3 sentences)

EXPLANATION: (deeper explanation, how and why it works)

EXAMPLE: (one real-world example that makes it click)

PRACTICE: (one hands-on exercise they can do in {minutes} minutes)

PREVIEW: (one sentence teasing what comes next)

Match depth to {minutes} minutes. Day {day} of {total_days} = {"fundamentals" if day <= total_days//3 else "application" if day <= 2*total_days//3 else "mastery"}."""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=800
    )
    return response.choices[0].message.content

# ─── EMAIL ───────────────────────────────────────────────────
def send_reminder_email(user_id, name, email, goal, day, total_days, lesson_url):
    sad_face_svg = """
    <svg width="80" height="80" viewBox="0 0 70 70" xmlns="http://www.w3.org/2000/svg">
      <circle cx="35" cy="35" r="30" fill="#00ffe0" opacity="0.15"/>
      <circle cx="35" cy="35" r="28" fill="none" stroke="#00ffe0" stroke-width="2"/>
      <circle cx="26" cy="28" r="4" fill="#00ffe0"/>
      <circle cx="44" cy="28" r="4" fill="#00ffe0"/>
      <path d="M24 46 Q35 38 46 46" stroke="#00ffe0" stroke-width="2.5" fill="none" stroke-linecap="round"/>
      <line x1="22" y1="22" x2="26" y2="26" stroke="#00ffe0" stroke-width="1.5" opacity="0.5"/>
      <line x1="48" y1="22" x2="44" y2="26" stroke="#00ffe0" stroke-width="1.5" opacity="0.5"/>
    </svg>"""

    motivations = [
        "The people who show up every day are the ones who change their lives.",
        "5 minutes today beats zero minutes forever.",
        "You started this for a reason. That reason hasn't changed.",
        "Every expert was once a beginner who didn't quit.",
        "Your future self is watching. Don't let them down."
    ]
    import random
    motivation = random.choice(motivations)
    pct = round((day / total_days) * 100)

    html = f"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <style>
    @keyframes bounce {{
      0%,100%{{transform:translateY(0)}}
      50%{{transform:translateY(-8px)}}
    }}
    @keyframes pulse {{
      0%,100%{{opacity:1}}
      50%{{opacity:0.5}}
    }}
    body {{ margin:0; padding:0; background:#000; font-family:'Helvetica Neue',Arial,sans-serif; color:#e0fff8; }}
    .wrap {{ max-width:560px; margin:0 auto; padding:40px 20px; }}
    .logo {{ font-size:22px; font-weight:900; letter-spacing:-0.5px; margin-bottom:40px; }}
    .logo span {{ color:#00ffe0; }}
    .mascot-wrap {{ text-align:center; margin-bottom:24px; animation:bounce 2s ease-in-out infinite; }}
    .card {{ background:rgba(0,255,224,0.04); border:1px solid rgba(0,255,224,0.15); border-radius:20px; padding:32px; margin-bottom:20px; }}
    .headline {{ font-size:28px; font-weight:900; letter-spacing:-1px; line-height:1.1; margin-bottom:12px; }}
    .aq {{ color:#00ffe0; text-shadow:0 0 20px rgba(0,255,224,0.4); }}
    .sub {{ font-size:15px; color:rgba(180,255,240,0.6); line-height:1.7; margin-bottom:24px; }}
    .prog-label {{ font-size:12px; color:rgba(180,255,240,0.5); margin-bottom:8px; }}
    .prog-bar {{ height:5px; background:rgba(0,255,224,0.1); border-radius:3px; overflow:hidden; margin-bottom:24px; }}
    .prog-fill {{ height:100%; width:{pct}%; background:#00ffe0; border-radius:3px; }}
    .cta {{ display:block; text-align:center; padding:16px 32px; background:#00ffe0; color:#000; text-decoration:none; border-radius:999px; font-weight:800; font-size:16px; margin-bottom:20px; }}
    .motivation {{ font-size:14px; color:rgba(180,255,240,0.5); text-align:center; font-style:italic; border-top:1px solid rgba(0,255,224,0.08); padding-top:20px; margin-top:8px; line-height:1.6; }}
    .day-badge {{ display:inline-block; background:rgba(0,255,224,0.08); border:1px solid rgba(0,255,224,0.2); border-radius:999px; padding:4px 14px; font-size:12px; font-weight:700; color:#00ffe0; margin-bottom:16px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="logo">Learn<span>Loop</span></div>
    <div class="mascot-wrap">{sad_face_svg}</div>
    <div class="card">
      <div class="day-badge">Day {day} of {total_days}</div>
      <div class="headline">Psst... <span class="aq">{name}</span>,<br>we miss you 👀</div>
      <div class="sub">Your <strong style="color:#e0fff8">{goal}</strong> lesson is waiting. It's only {minutes} minutes. You've already come {pct}% of the way — don't stop now.</div>
      <div class="prog-label">Your progress</div>
      <div class="prog-bar"><div class="prog-fill"></div></div>
      <a href="{lesson_url}" class="cta">Open today's lesson →</a>
      <div class="motivation">"{motivation}"</div>
    </div>
  </div>
</body>
</html>"""

    try:
        resend.Emails.send({
            "from": "LearnLoop <onboarding@resend.dev>",
            "to": email,
            "subject": f"Day {day} is waiting for you, {name} 👀",
            "html": html
        })
        print(f"Reminder sent to {name} ({email})")
    except Exception as e:
        print(f"Email error: {e}")

# ─── SCHEDULER ───────────────────────────────────────────────
def check_and_send_reminders():
    now = datetime.now().strftime("%H:%M")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT id, name, email, goal, days, minutes, remind_time, current_day, last_reminded
        FROM users
        WHERE remind_time = ? AND current_day <= days
    """, (now,))
    users = c.fetchall()

    for user in users:
        uid, name, email, goal, total_days, minutes, remind_time, current_day, last_reminded = user
        today = datetime.now().strftime("%Y-%m-%d")

        if last_reminded == today:
            continue

        lesson_url = f"http://127.0.0.1:5000/lesson/{uid}/{current_day}"
        send_reminder_email(uid, name, email, goal, current_day, total_days, lesson_url)

        c.execute("UPDATE users SET last_reminded = ? WHERE id = ?", (today, uid))

    conn.commit()
    conn.close()

scheduler = BackgroundScheduler()
scheduler.add_job(check_and_send_reminders, 'interval', minutes=1)
scheduler.start()
atexit.register(lambda: scheduler.shutdown())

# ─── ROUTES ──────────────────────────────────────────────────
@app.route("/")
def home():
    return render_template("home.html")

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        goal = request.form["goal"]
        days = int(request.form["days"])
        minutes = int(request.form["minutes"])
        remind_time = request.form["remind_time"]

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute(
            "INSERT INTO users (name, email, goal, days, minutes, remind_time, current_day) VALUES (?,?,?,?,?,?,1)",
            (name, email, goal, days, minutes, remind_time)
        )
        user_id = c.lastrowid
        lesson = generate_lesson(name, goal, 1, days, minutes)
        c.execute("INSERT INTO lessons (user_id, day_number, content) VALUES (?,?,?)", (user_id, 1, lesson))
        conn.commit()
        conn.close()

        return redirect(url_for("lesson", user_id=user_id, day=1))

    return render_template("signup.html")

@app.route("/lesson/<int:user_id>/<int:day>")
def lesson(user_id, day):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT name, goal, days, minutes FROM users WHERE id = ?", (user_id,))
    user = c.fetchone()
    c.execute("SELECT content FROM lessons WHERE user_id = ? AND day_number = ?", (user_id, day))
    lesson_row = c.fetchone()
    conn.close()

    if not user or not lesson_row:
        return redirect(url_for("home"))

    lesson_text = lesson_row[0]
    sections = {}
    current_key = None
    current_lines = []

    for line in lesson_text.split("\n"):
        line = line.strip()
        matched = False
        for key in ["TITLE","DEFINITION","EXPLANATION","EXAMPLE","PRACTICE","PREVIEW"]:
            if line.startswith(key + ":"):
                if current_key:
                    sections[current_key] = " ".join(current_lines).strip()
                current_key = key
                current_lines = [line[len(key)+1:].strip()]
                matched = True
                break
        if not matched and current_key and line:
            current_lines.append(line)
    if current_key:
        sections[current_key] = " ".join(current_lines).strip()

    return render_template("lesson.html", user=user, sections=sections, day=day)

@app.route("/next_lesson/<int:user_id>/<int:day>")
def next_lesson(user_id, day):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT name, goal, days, minutes FROM users WHERE id = ?", (user_id,))
    user = c.fetchone()

    if not user or day >= user[2]:
        conn.close()
        return redirect(url_for("home"))

    next_day = day + 1
    c.execute("SELECT content FROM lessons WHERE user_id = ? AND day_number = ?", (user_id, next_day))
    existing = c.fetchone()

    if not existing:
        lesson = generate_lesson(user[0], user[1], next_day, user[2], user[3])
        c.execute("INSERT INTO lessons (user_id, day_number, content) VALUES (?,?,?)", (user_id, next_day, lesson))
        conn.commit()

    c.execute("UPDATE users SET current_day = ? WHERE id = ? AND current_day < ?", (next_day, user_id, next_day))
    conn.commit()
    conn.close()
    return redirect(url_for("lesson", user_id=user_id, day=next_day))

@app.route("/dashboard")
def dashboard():
    users = get_users()
    return render_template("dashboard.html", users=users)

@app.route("/delete/<int:user_id>", methods=["POST"])
def delete_user(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM users WHERE id = ?", (user_id,))
    c.execute("DELETE FROM lessons WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("dashboard"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)