# -*- coding: utf-8 -*-
"""منصة شرعية للصف الثالث الثانوي الأزهري - الخادم والتطبيق الرئيسي"""
import os, sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, flash, g, send_from_directory, abort
from jinja2 import ChoiceLoader, FileSystemLoader
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "platform.db")
app = Flask(__name__, static_folder=None)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", os.urandom(24).hex())
# يدعم القوالب سواء جوه فولدر templates أو على الجذر مباشرة
app.jinja_loader = ChoiceLoader([app.jinja_loader, FileSystemLoader(BASE)])

@app.route("/static/<path:filename>", endpoint="static")
def static_files(filename):
    p = os.path.join(BASE, "static", filename)
    if os.path.exists(p):
        return send_from_directory(os.path.join(BASE, "static"), filename)
    if filename.endswith(".css") and os.path.exists(os.path.join(BASE, filename)):
        return send_from_directory(BASE, filename)
    abort(404)

SECTIONS = {"علمي": "علمي", "أدبي": "أدبي"}

# ---------- قاعدة البيانات ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_e):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    db = sqlite3.connect(DB_PATH)
    c = db.cursor()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_name TEXT NOT NULL,
        parent_name TEXT NOT NULL,
        student_phone TEXT NOT NULL,
        parent_phone TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        section TEXT NOT NULL CHECK (section IN ('علمي','أدبي')),
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        section TEXT NOT NULL CHECK (section IN ('علمي','أدبي','عام')),
        teacher TEXT NOT NULL DEFAULT '',
        video_url TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL REFERENCES students(id),
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS replies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
        student_id INTEGER NOT NULL REFERENCES students(id),
        body TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """)
    # بيانات تجريبية للكورسات لو الجدول فاضي
    if c.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 0:
        now = datetime.now().isoformat(timespec="seconds")
        rows = [
            ("القرآن الكريم وتجويد", "سور القرآن الكريم وقواعد التجويد للصف الثالث الثانوي الأزهري.", "عام", "أ. الشيخ محمد"),
            ("الفقه", "الفقه على المذهب الشافعي: العبادات والمعاملات.", "عام", "أ. الشيخ أحمد"),
            ("الفيزياء", "الموجات والضوء والكهربية المغناطيسية مع مسائل الامتحانات.", "علمي", "أ. خالد"),
            ("الكيمياء", "الكيمياء العضوية والحلقات والتحليل الكمي.", "علمي", "أ. هدى"),
            ("الأحياء", "الجينات والتكاثر وبيانات الامتحانات.", "علمي", "أ. منى"),
            ("التاريخ", "تاريخ مصر من الحملة الفرنسية حتى ثورة 1919.", "أدبي", "أ. سيد"),
            ("الجغرافيا", "الجغرافيا الطبيعية والبشرية لجمهورية مصر العربية.", "أدبي", "أ. نورا"),
            ("الفلسفة والمنطق", "نظريات المعرفة والمنطق مع تحليل نصوص.", "أدبي", "أ. إسلام"),
        ]
        c.executemany("INSERT INTO courses (title, description, section, teacher, created_at) VALUES (?,?,?,?,?)",
                      [(t, d, s, te, now) for (t, d, s, te) in rows])
    db.commit()
    db.close()

def current_student():
    sid = session.get("student_id")
    if not sid:
        return None
    return get_db().execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()

@app.context_processor
def inject_user():
    return {"user": current_student()}

# ---------- الصفحات ----------
@app.route("/")
def home():
    db = get_db()
    stats = {
        "students": db.execute("SELECT COUNT(*) FROM students").fetchone()[0],
        "courses": db.execute("SELECT COUNT(*) FROM courses").fetchone()[0],
        "posts": db.execute("SELECT COUNT(*) FROM posts").fetchone()[0],
    }
    latest = db.execute("SELECT * FROM courses ORDER BY id DESC LIMIT 3").fetchall()
    return render_template("index.html", stats=stats, latest=latest)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        student_name = request.form.get("student_name", "").strip()
        parent_name = request.form.get("parent_name", "").strip()
        student_phone = request.form.get("student_phone", "").strip()
        parent_phone = request.form.get("parent_phone", "").strip()
        email = request.form.get("email", "").strip().lower()
        section = request.form.get("section", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        errors = []
        if not all([student_name, parent_name, student_phone, parent_phone, email, section]):
            errors.append("من فضلك اكمل كل البيانات.")
        if section not in SECTIONS:
            errors.append("اختر القسم: علمي أو أدبي.")
        if not (len(student_phone) >= 8 and student_phone.isdigit()):
            errors.append("رقم هاتف الطالب غير صحيح.")
        if not (len(parent_phone) >= 8 and parent_phone.isdigit()):
            errors.append("رقم هاتف ولي الأمر غير صحيح.")
        if "@" not in email or "." not in email:
            errors.append("البريد الإلكتروني غير صحيح.")
        if len(password) < 8:
            errors.append("كلمة المرور يجب أن تكون 8 أحرف على الأقل.")
        if password != confirm:
            errors.append("كلمة المرور وتأكيد كلمة المرور غير متطابقين.")
        if not errors and get_db().execute("SELECT id FROM students WHERE email=?", (email,)).fetchone():
            errors.append("هذا البريد الإلكتروني مسجل بالفعل.")
        if errors:
            for e in errors:
                flash(e)
            return render_template("register.html", form=request.form), 400
        db = get_db()
        db.execute("""INSERT INTO students (student_name, parent_name, student_phone, parent_phone, email, section, password_hash, created_at)
                      VALUES (?,?,?,?,?,?,?,?)""",
                   (student_name, parent_name, student_phone, parent_phone, email, section,
                    generate_password_hash(password), datetime.now().isoformat(timespec="seconds")))
        db.commit()
        row = db.execute("SELECT id FROM students WHERE email=?", (email,)).fetchone()
        session["student_id"] = row["id"]
        flash("تم إنشاء حسابك بنجاح، أهلاً بك!")
        return redirect(url_for("home"))
    return render_template("register.html", form={})

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        row = get_db().execute("SELECT * FROM students WHERE email=?", (email,)).fetchone()
        if row and check_password_hash(row["password_hash"], password):
            session["student_id"] = row["id"]
            flash("تم تسجيل الدخول بنجاح.")
            return redirect(url_for("home"))
        flash("البريد الإلكتروني أو كلمة المرور غير صحيحة.")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.pop("student_id", None)
    flash("تم تسجيل الخروج.")
    return redirect(url_for("home"))

@app.route("/courses")
def courses():
    sec = request.args.get("section", "")
    db = get_db()
    if sec in SECTIONS:
        rows = db.execute("SELECT * FROM courses WHERE section IN (?, 'عام') ORDER BY id DESC", (sec,)).fetchall()
    else:
        rows = db.execute("SELECT * FROM courses ORDER BY id DESC").fetchall()
    my_sec = user["section"] if (user := current_student()) else ""
    chosen = sec or my_sec
    return render_template("courses.html", rows=rows, chosen=chosen)

@app.route("/forum")
def forum():
    db = get_db()
    rows = db.execute("""SELECT p.*, s.student_name FROM posts p JOIN students s ON s.id=p.student_id
                         ORDER BY p.id DESC""").fetchall()
    return render_template("forum.html", rows=rows)

@app.route("/forum/new", methods=["POST"])
def forum_new():
    user = current_student()
    if not user:
        flash("سجل دخولك أولًا لتشارك في المنتدى.")
        return redirect(url_for("login"))
    title = request.form.get("title", "").strip()
    body = request.form.get("body", "").strip()
    if not title or not body:
        flash("اكتب عنوان ورسالة للموضوع.")
        return redirect(url_for("forum"))
    db = get_db()
    db.execute("INSERT INTO posts (student_id, title, body, created_at) VALUES (?,?,?,?)",
               (user["id"], title, body, datetime.now().isoformat(timespec="seconds")))
    db.commit()
    return redirect(url_for("forum"))

@app.route("/forum/<int:post_id>", methods=["GET"])
def forum_thread(post_id):
    db = get_db()
    post = db.execute("""SELECT p.*, s.student_name, s.section FROM posts p JOIN students s ON s.id=p.student_id
                         WHERE p.id=?""", (post_id,)).fetchone()
    if not post:
        return "الموضوع غير موجود", 404
    replies = db.execute("""SELECT r.*, s.student_name FROM replies r JOIN students s ON s.id=r.student_id
                            WHERE r.post_id=? ORDER BY r.id""", (post_id,)).fetchall()
    return render_template("forum_thread.html", post=post, replies=replies)

@app.route("/forum/<int:post_id>/reply", methods=["POST"])
def forum_reply(post_id):
    user = current_student()
    if not user:
        flash("سجل دخولك أولًا لترد.")
        return redirect(url_for("login"))
    body = request.form.get("body", "").strip()
    if not body:
        flash("اكتب الرد.")
        return redirect(url_for("forum_thread", post_id=post_id))
    db = get_db()
    db.execute("INSERT INTO replies (post_id, student_id, body, created_at) VALUES (?,?,?,?)",
               (post_id, user["id"], body, datetime.now().isoformat(timespec="seconds")))
    db.commit()
    return redirect(url_for("forum_thread", post_id=post_id))

@app.route("/account")
def account():
    user = current_student()
    if not user:
        flash("سجل دخولك أولًا.")
        return redirect(url_for("login"))
    db = get_db()
    my_posts = db.execute("SELECT COUNT(*) FROM posts WHERE student_id=?", (user["id"],)).fetchone()[0]
    my_replies = db.execute("SELECT COUNT(*) FROM replies WHERE student_id=?", (user["id"],)).fetchone()[0]
    return render_template("account.html", stats={"posts": my_posts, "replies": my_replies})

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=False)
