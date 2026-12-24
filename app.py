import hmac, os, secrets, sqlite3, uuid
from datetime import datetime
from functools import wraps
from flask import Flask, g, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from urllib.parse import urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "cmms.db")
UPLOAD = os.path.join(BASE, "static", "uploads")
STATUS = {"normal": "ปกติ", "broken": "ชำรุด", "repairing": "กำลังซ่อม"}

app = Flask(__name__)
APP_ENV = os.environ.get("CMMS_ENV", "development").lower()
app.config["DEBUG"] = APP_ENV == "development"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = APP_ENV == "production"
secret_key = os.environ.get("CMMS_SECRET_KEY")
if not secret_key:
    if APP_ENV == "production":
        raise RuntimeError("CMMS_SECRET_KEY must be configured in production")
    secret_key = secrets.token_hex(32)
    app.logger.warning("CMMS_SECRET_KEY is unset; sessions will expire when the app restarts")
app.secret_key = secret_key
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024   # จำกัดไฟล์ 5MB


# ---------- Database ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row          # เรียกคอลัมน์ด้วยชื่อได้ เช่น row["name"]
        g.db.execute("PRAGMA foreign_keys=ON")  # SQLite ต้องเปิดเองถึงจะบังคับ FK
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()

def init_db():
    os.makedirs(UPLOAD, exist_ok=True)
    c = sqlite3.connect(DB)
    c.executescript(open(os.path.join(BASE, "schema.sql"), encoding="utf-8").read())
    has_users = c.execute("SELECT 1 FROM users").fetchone()
    if APP_ENV == "production":
        passwords = {
            "admin": os.environ.get("CMMS_ADMIN_PASSWORD"),
            "tech": os.environ.get("CMMS_TECH_PASSWORD"),
        }
        if not all(passwords.values()):
            c.close()
            raise RuntimeError("CMMS_ADMIN_PASSWORD and CMMS_TECH_PASSWORD must be configured in production")
        for username, password, role, full_name in [
            ("admin", passwords["admin"], "admin", "สมชาย หัวหน้างาน"),
            ("tech", passwords["tech"], "technician", "สมหมาย ช่างซ่อม"),
        ]:
            c.execute("""INSERT INTO users(username,password_hash,role,full_name) VALUES(?,?,?,?)
                ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash,
                role=excluded.role, full_name=excluded.full_name""",
                (username, generate_password_hash(password), role, full_name))
    elif not has_users:   # บัญชีตัวอย่างใช้เฉพาะโหมดพัฒนา
        for u, p, r, n in [("admin", "admin123", "admin", "สมชาย หัวหน้างาน"),
                           ("tech", "tech123", "technician", "สมหมาย ช่างซ่อม")]:
            c.execute("INSERT INTO users(username,password_hash,role,full_name) VALUES(?,?,?,?)",
                      (u, generate_password_hash(p), r, n))
    if not has_users:
        for code, name, loc in [("M-001", "เครื่องกลึง CNC", "โรงงาน A"),
                                ("M-002", "เครื่องปั๊มโลหะ", "โรงงาน A"),
                                ("M-003", "สายพานลำเลียง", "โรงงาน B")]:
            c.execute("INSERT INTO machines(code,name,location) VALUES(?,?,?)", (code, name, loc))
    c.commit()
    c.close()


# ---------- Auth ----------
def login_required(role=None):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            if "user" not in session:
                return redirect(url_for("login"))
            if role and session["user"]["role"] != role:
                abort(403)
            return f(*a, **k)
        return w
    return deco

def csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]

@app.before_request
def protect_from_csrf():
    if request.method == "POST":
        expected = session.get("_csrf_token")
        submitted = request.form.get("csrf_token", "")
        if not expected or not submitted or not hmac.compare_digest(expected, submitted):
            abort(400)

@app.context_processor
def inject():
    return {"STATUS": STATUS, "csrf_token": csrf_token, "IS_DEVELOPMENT": APP_ENV == "development"}

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE username=?",
                         (request.form["username"].strip(),)).fetchone()
        if u and check_password_hash(u["password_hash"], request.form["password"]):
            session.clear()
            session["user"] = {"id": u["id"], "role": u["role"], "full_name": u["full_name"]}
            return redirect(url_for("index"))
        flash("ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@login_required()
def index():
    return redirect(url_for("dashboard" if session["user"]["role"] == "admin" else "machines"))

@app.errorhandler(403)
def forbidden(_):
    return "ไม่มีสิทธิ์เข้าถึงหน้านี้ (403)", 403

# ---------- Machine CRUD ----------
@app.route("/machines")
@login_required()
def machines():
    q = request.args.get("q", "").strip()
    sql = "SELECT * FROM machines"
    args = []
    if q:
        sql += " WHERE code LIKE ? OR name LIKE ? OR location LIKE ?"
        args = [f"%{q}%", f"%{q}%", f"%{q}%"]
    rows = db().execute(sql + " ORDER BY code", args).fetchall()
    return render_template("machines.html", rows=rows, q=q)

@app.route("/machines/add", methods=["GET", "POST"])
@app.route("/machines/<int:mid>/edit", methods=["GET", "POST"])
@login_required("admin")
def machine_form(mid=None):
    m = db().execute("SELECT * FROM machines WHERE id=?", (mid,)).fetchone() if mid else None
    if mid and not m:
        abort(404)
    if request.method == "POST":
        code, name, loc = (request.form[k].strip() for k in ("code", "name", "location"))
        if not code or not name:
            flash("กรุณากรอกรหัสและชื่อเครื่องจักร")
            return render_template("machine_form.html", m=request.form, is_edit=bool(mid))
        try:
            if m:
                db().execute("UPDATE machines SET code=?,name=?,location=? WHERE id=?", (code, name, loc, mid))
            else:
                db().execute("INSERT INTO machines(code,name,location) VALUES(?,?,?)", (code, name, loc))
            db().commit()
        except sqlite3.IntegrityError:          # รหัสซ้ำ (UNIQUE)
            flash("รหัสเครื่องจักรนี้มีอยู่แล้ว")
            return render_template("machine_form.html", m=request.form, is_edit=bool(mid))
        flash("บันทึกข้อมูลเรียบร้อย")
        return redirect(url_for("machines"))
    return render_template("machine_form.html", m=m, is_edit=bool(mid))

@app.route("/machines/<int:mid>/delete", methods=["POST"])
@login_required("admin")
def machine_delete(mid):
    db().execute("DELETE FROM machines WHERE id=?", (mid,))
    db().commit()
    flash("ลบเครื่องจักรแล้ว")
    return redirect(url_for("machines"))

# ---------- Maintenance ----------
def get_machine(mid):
    m = db().execute("SELECT * FROM machines WHERE id=?", (mid,)).fetchone()
    if not m:
        abort(404)
    return m

def save_image():
    f = request.files.get("image")
    if f and f.filename:
        ext = os.path.splitext(f.filename)[1].lower()
        if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
            name = uuid.uuid4().hex + ext          # ตั้งชื่อใหม่ กันชื่อซ้ำ/ชื่อแปลก
            f.save(os.path.join(UPLOAD, name))
            return "uploads/" + name
        flash("รองรับเฉพาะไฟล์รูปภาพ (jpg, png, gif, webp)")
    image_url = request.form.get("image_url", "").strip()
    if image_url:
        parsed = urlparse(image_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            flash("URL รูปภาพต้องขึ้นต้นด้วย http:// หรือ https://")
            return None
    return image_url or None   # ไม่มีไฟล์ → ใช้ URL แทน

@app.route("/machines/<int:mid>")
@login_required()
def machine_detail(mid):
    logs = db().execute("""SELECT l.*, r.full_name reporter, t.full_name tech FROM maintenance_logs l
        JOIN users r ON r.id=l.reported_by LEFT JOIN users t ON t.id=l.technician_id
        WHERE machine_id=? ORDER BY l.id DESC""", (mid,)).fetchall()
    return render_template("machine.html", m=get_machine(mid), logs=logs,
                           today=datetime.now().strftime("%Y-%m-%d"))

@app.route("/machines/<int:mid>/report", methods=["POST"])
@login_required()
def report(mid):
    m = get_machine(mid)
    symptom = request.form["symptom"].strip()
    if m["status"] != "normal" or not symptom:
        flash("แจ้งซ่อมไม่ได้: เครื่องต้องอยู่สถานะปกติ และต้องระบุอาการ")
        return redirect(url_for("machine_detail", mid=mid))
    db().execute("INSERT INTO maintenance_logs(machine_id,reported_by,symptom,image_path,reported_at) VALUES(?,?,?,?,?)",
                 (mid, session["user"]["id"], symptom, save_image(), datetime.now().strftime("%Y-%m-%d %H:%M")))
    db().execute("UPDATE machines SET status='broken' WHERE id=?", (mid,))
    db().commit()
    flash("แจ้งชำรุดเรียบร้อย")
    return redirect(url_for("machine_detail", mid=mid))

@app.route("/machines/<int:mid>/accept", methods=["POST"])
@login_required("technician")
def accept(mid):
    if get_machine(mid)["status"] == "broken":
        cur = db().execute("UPDATE maintenance_logs SET status='in_progress', technician_id=? WHERE machine_id=? AND status='open'",
                           (session["user"]["id"], mid))
        if not cur.rowcount:
            db().rollback()
            flash("ไม่พบรายการแจ้งซ่อมที่รอรับงาน")
            return redirect(url_for("machine_detail", mid=mid))
        db().execute("UPDATE machines SET status='repairing' WHERE id=?", (mid,))
        db().commit()
        flash("รับงานซ่อมแล้ว")
    return redirect(url_for("machine_detail", mid=mid))

@app.route("/machines/<int:mid>/finish", methods=["POST"])
@login_required("technician")
def finish(mid):
    solution = request.form.get("solution", "").strip()
    if get_machine(mid)["status"] != "repairing" or not solution:
        flash("ต้องอยู่สถานะกำลังซ่อม และระบุวิธีแก้ไข")
        return redirect(url_for("machine_detail", mid=mid))
    try:
        repaired_at = datetime.strptime(request.form.get("repaired_at", ""), "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        flash("กรุณาระบุวันที่ซ่อมเสร็จให้ถูกต้อง")
        return redirect(url_for("machine_detail", mid=mid))
    cur = db().execute("UPDATE maintenance_logs SET status='done', solution=?, repaired_at=?, technician_id=? WHERE machine_id=? AND status='in_progress'",
                       (solution, repaired_at, session["user"]["id"], mid))
    if not cur.rowcount:
        db().rollback()
        flash("ไม่พบรายการซ่อมที่กำลังดำเนินการ")
        return redirect(url_for("machine_detail", mid=mid))
    db().execute("UPDATE machines SET status='normal' WHERE id=?", (mid,))
    db().commit()
    flash("ซ่อมเสร็จ เปลี่ยนสถานะเป็นปกติแล้ว")
    return redirect(url_for("machine_detail", mid=mid))

@app.route("/history")
@login_required()
def history():
    q = request.args.get("q", "").strip()
    sql, args = """SELECT l.*, m.code, m.name mname, r.full_name reporter, t.full_name tech
        FROM maintenance_logs l JOIN machines m ON m.id=l.machine_id
        JOIN users r ON r.id=l.reported_by LEFT JOIN users t ON t.id=l.technician_id
        WHERE 1=1""", []
    if q:                                           # ค้นประวัติจากรหัสหรือชื่อเครื่อง
        sql += " AND (m.code LIKE ? OR m.name LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    logs = db().execute(sql + " ORDER BY l.id DESC", args).fetchall()
    return render_template("history.html", logs=logs, q=q)

# ---------- Dashboard ----------
@app.route("/dashboard")
@login_required("admin")
def dashboard():
    rows = db().execute("SELECT status, COUNT(*) n FROM machines GROUP BY status").fetchall()
    counts = {s: 0 for s in STATUS}                       # เริ่มทุกสถานะที่ 0 กันสถานะที่ไม่มีเครื่องหาย
    counts.update({r["status"]: r["n"] for r in rows})
    counts["total"] = sum(counts[s] for s in STATUS)
    problems = db().execute("SELECT * FROM machines WHERE status!='normal' ORDER BY status").fetchall()
    q = request.args.get("q", "").strip()
    results = None
    if q:                                           # ค้นหาในหน้า Dashboard เลย
        results = db().execute("SELECT * FROM machines WHERE code LIKE ? OR name LIKE ? ORDER BY code",
                               (f"%{q}%", f"%{q}%")).fetchall()
    recent_logs = db().execute("""SELECT l.id, l.machine_id, l.reported_at, l.symptom, l.status,
        m.code, m.name FROM maintenance_logs l JOIN machines m ON m.id=l.machine_id
        ORDER BY l.id DESC LIMIT 5""").fetchall()
    return render_template("dashboard.html", c=counts, problems=problems, q=q,
                           results=results, recent_logs=recent_logs)
init_db()
if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])