import os
import re
import secrets
import sqlite3
from models import Access, User
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    g,
    request,
    session,
    redirect,
    render_template,
    flash,
    abort,
    url_for,
)
from werkzeug.security import generate_password_hash, check_password_hash

ROOT = Path(__file__).parent
app = Flask(__name__)
app.config.update(
    DATABASE=os.getenv("RELAY_DB", str(ROOT / "relay.db")),
    SECRET_KEY=os.getenv("RELAY_SECRET") or secrets.token_hex(32),
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=128000,
)
STAGES = ["To do", "In progress", "Review", "Done"]
PRIORITIES = ["High", "Medium", "Low"]


def db():
    if "conn" not in g:
        g.conn = sqlite3.connect(app.config["DATABASE"])
        g.conn.row_factory = sqlite3.Row
        g.conn.execute("PRAGMA foreign_keys=ON")
    return g.conn


def sql(query, *args):
    return db().execute(query, args)


def one(query, *args):
    return sql(query, *args).fetchone()


@app.teardown_appcontext
def close(_):
    if "conn" in g:
        g.conn.close()


def init():
    with app.app_context():
        db().executescript((ROOT / "schema.sql").read_text())


init()


class InputError(ValueError):
    pass


def field(key, limit=90, optional=False):
    value = request.form.get(key, "").strip()
    if len(value) > limit or (not value and not optional):
        raise InputError(f'Check {key.replace("_", " ")} (maximum {limit} characters).')
    return value


def new_id(table, start):
    used = {r[0] for r in sql(f"SELECT id FROM {table}")}
    available = list(set(range(start, start * 10)) - used)
    if not available:
        raise InputError(f"No free IDs for {table}.")
    return secrets.choice(available)


def audit(action, project=None):
    sql(
        "INSERT INTO history(actor,project,action) VALUES(?,?,?)",
        g.user.id,
        project,
        action,
    )


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def bucket(task):
    left = datetime.fromisoformat(task["deadline"]) - now()
    return (
        "Overdue"
        if left.total_seconds() < 0
        else "Next 24 hours" if left < timedelta(days=1) else "Later"
    )


def account_by_id(uid):
    return User.load(
        one("SELECT id, first,last,department,admin FROM users WHERE id=?", uid)
    )


@app.before_request
def prepare():
    if request.endpoint == "static":
        return
    session.setdefault("csrf", secrets.token_urlsafe())
    if request.method == "POST":
        if request.form.get("csrf") != session["csrf"]:
            abort(400)
        db().execute("BEGIN IMMEDIATE")
    g.user = account_by_id(session.get("uid"))


@app.after_request
def finish(response):
    if "conn" in g and response.status_code < 400:
        db().commit()
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(InputError)
def invalid(error):
    db().rollback()
    flash(str(error))
    pid = (request.view_args or {}).get("pid")
    return redirect(
        url_for("home", pid=pid)
        if pid
        else request.path if request.endpoint == "auth" else "/"
    )


def secured(fn):
    @wraps(fn)
    def wrapper(**kwargs):
        if not g.user:
            return redirect("/login")
        if "pid" in kwargs:
            pid = kwargs["pid"]
            p = one("SELECT * FROM projects WHERE id=?", pid)
            if not p:
                abort(404)
            g.access = Access(g.user, p)
            if not g.access.manager and not one(
                "SELECT 1 FROM members WHERE project=? AND user=?", pid, g.user.id
            ):
                abort(403)
        return fn(**kwargs)

    return wrapper


@app.route("/<any(login,register):mode>", methods=["GET", "POST"])
def auth(mode):
    if request.method == "GET":
        return render_template("auth.html", register=mode == "register")
    password = request.form.get("password", "")
    if not password.strip() or len(password) > 256:
        raise InputError("Enter a password up to 256 characters.")
    if mode == "register":
        email = field("email", 254).lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", email):
            raise InputError("Enter a valid email address.")
        if one("SELECT 1 FROM users WHERE email=?", email):
            raise InputError("Email already registered.")
        uid = new_id("users", 1000)
        sql(
            "INSERT INTO users(id,first,last,email,department,password_hash) VALUES(?,?,?,?,?,?)",
            uid,
            field("first", 35),
            field("last", 35),
            email,
            field("department", 40).title(),
            generate_password_hash(password),
        )
        flash(f"Your sign-in ID is {uid}. Keep this number for your next visit.")
    else:
        account = one("SELECT * FROM users WHERE id=?", field("username", 4))
        if not account or not check_password_hash(account["password_hash"], password):
            raise InputError("Incorrect user ID or password.")
        uid = account["id"]
    session["uid"] = uid
    session["csrf"] = secrets.token_urlsafe()
    g.user = account_by_id(uid)
    audit("Registered" if mode == "register" else "Signed in")
    return redirect("/")


@app.post("/logout")
@secured
def logout():
    audit("Signed out")
    session.clear()
    return redirect("/login")


def members(pid):
    return {
        r["id"]: r
        for r in sql(
            """SELECT id,first,last,department FROM members
        JOIN users ON user=id WHERE project=? ORDER BY first""",
            pid,
        )
    }


@app.get("/")
@app.get("/board/<int:pid>")
@secured
def home(pid=None):
    uid = g.user.id
    projects = sql(
        """SELECT * FROM projects WHERE ? OR id IN
        (SELECT project FROM members WHERE user=?) ORDER BY id""",
        g.user.admin,
        uid,
    ).fetchall()
    view = request.args.get("view", "board")
    if not pid and projects and view == "board":
        return redirect("/board/" + str(projects[0]["id"]))
    people = members(pid)
    tasks, assigned = [], {}
    if pid or view == "mine":
        tasks = sql(
            """SELECT t.*,p.name AS board FROM tasks t JOIN projects p ON t.project=p.id
            WHERE t.project=? OR (? AND t.id IN (SELECT task FROM assignments WHERE user=?))
            ORDER BY priority,deadline,id""",
            pid,
            view == "mine",
            uid,
        ).fetchall()
        for task in tasks:
            assigned[task["id"]] = sql(
                """SELECT id,first,last FROM users JOIN assignments ON user=id
                WHERE task=? ORDER BY first""",
                task["id"],
            ).fetchall()
    events = (
        sql(
            """SELECT h.*,u.first,u.last FROM history h JOIN users u ON h.actor=u.id
        WHERE ? OR actor=? OR project IN (SELECT project FROM members WHERE user=?)
        ORDER BY h.id DESC""",
            g.user.admin,
            uid,
            uid,
        ).fetchall()
        if view == "history"
        else []
    )
    return render_template(
        "home.html",
        projects=projects,
        p=g.access.project if pid else None,
        people=people,
        tasks=tasks,
        assigned=assigned,
        stages=STAGES,
        events=events,
        priorities=PRIORITIES,
        view=view,
        bucket=bucket,
        uid=uid,
        now=now(),
    )


def user_id(value):
    if not re.fullmatch("[1-9][0-9]{3}", value) or not one(
        "SELECT 1 FROM users WHERE id=?", value
    ):
        raise InputError(f"Unknown user ID {value}.")
    return int(value)


@app.post("/project")
@app.post("/board/<int:pid>/project")
@secured
def project(pid=None):
    if pid and not g.access.manager:
        abort(403)
    if pid and request.form.get("delete"):
        audit("Deleted project " + g.access.project["name"], pid)
        sql("DELETE FROM projects WHERE id=?", pid)
        return redirect("/")
    name = field("name")
    leader = g.access.project["leader"] if pid else g.user.id
    if g.user.admin:
        leader = user_id(field("leader", 4))
    ids = {
        user_id(v) for v in re.split(r"[,\s]+", field("members", 30000, True)) if v
    } | {leader}
    action = "Updated" if pid else "Created"
    if pid:
        sql("UPDATE projects SET name=?, leader=? WHERE id=?", name, leader, pid)
        for removed in members(pid).keys() - ids:
            sql(
                "DELETE FROM assignments WHERE user=? AND task IN (SELECT id FROM tasks WHERE project=?)",
                removed,
                pid,
            )
            sql("DELETE FROM members WHERE user=? AND project=?", removed, pid)
    else:
        pid = sql(
            "INSERT INTO projects(name,leader) VALUES(?,?)", name, leader
        ).lastrowid
    for member in ids:
        sql("INSERT OR IGNORE INTO members VALUES(?,?)", pid, member)
    audit(f"{action} project {name} · lead {leader} · members {sorted(ids)}", pid)
    return redirect(f"/board/{pid}")


@app.post("/board/<int:pid>/task")
@app.post("/board/<int:pid>/task/<int:tid>")
@secured
def task(pid, tid=None):
    access = g.access
    old = one("SELECT * FROM tasks WHERE id=? AND project=?", tid, pid)
    if tid is not None and not old:
        abort(404)
    if old and not access.edits(old):
        abort(403)
    if old and request.form.get("delete"):
        if not access.manager:
            abort(403)
        audit(f"Deleted #{tid} {old['name']}", pid)
        sql("DELETE FROM tasks WHERE id=?", tid)
        return redirect(f"/board/{pid}")
    name, description = field("name"), field("description", 3000, True)
    priority, status = field("priority"), field("status")
    if priority not in ("1", "2", "3") or status not in STAGES:
        raise InputError("Choose a priority and status.")
    try:
        deadline = datetime.strptime(field("deadline"), "%Y-%m-%dT%H:%M").isoformat(
            timespec="minutes"
        )
    except ValueError:
        raise InputError("Choose a valid date and time.")
    people = members(pid)
    if access.manager:
        dept = field("department", 40, True)
        if (
            dept
            and not (old and old["department"] == dept)
            and dept not in {u["department"] for u in people.values()}
        ):
            raise InputError("Select a project department.")
        ids = {user_id(i) for i in request.form.getlist("assignee")}
        if not ids <= people.keys():
            raise InputError("Choose project members only.")
    else:
        dept = old["department"] if old else g.user.department
        ids = {r[0] for r in sql("SELECT user FROM assignments WHERE task=?", tid)}
        if not old or request.form.get("join"):
            ids.add(g.user.id)
    cover = request.form.get("cover", str(old["cover"]) if old else "0")
    if cover not in ("0", "1", "2", "3"):
        raise InputError("Choose a valid cover.")
    values = (name, description, priority, status, deadline, dept)
    if old:
        sql(
            "UPDATE tasks SET name=?,description=?,priority=?,status=?,deadline=?,department=? WHERE id=?",
            *values,
            tid,
        )
        sql("DELETE FROM assignments WHERE task=?", tid)
    else:
        tid = new_id("tasks", 10)
        sql(
            "INSERT INTO tasks(name,description,priority,status,deadline,department,id,project) VALUES(?,?,?,?,?,?,?,?)",
            *values,
            tid,
            pid,
        )
    sql("UPDATE tasks SET cover=? WHERE id=?", cover, tid)
    for member in ids:
        sql("INSERT INTO assignments VALUES(?,?)", tid, member)
    action = "Updated" if old else "Created"
    audit(
        f"{action} #{tid} {name} · {status} · {PRIORITIES[int(priority)-1]} · {deadline} UTC · assigned {sorted(ids)}",
        pid,
    )
    return redirect(f"/board/{pid}")


@app.cli.command("promote")
def promote():
    """Give administrator access to an existing account from the local console."""
    import click

    uid = click.prompt("Registered user ID", type=int)
    if not account_by_id(uid):
        raise click.ClickException("Unknown account.")
    phone = click.prompt(
        "Private contact number", hide_input=True, confirmation_prompt=True
    )
    sql(
        "UPDATE users SET admin=1,phone_hash=? WHERE id=?",
        generate_password_hash(phone),
        uid,
    )
    g.user = account_by_id(uid)
    audit("Granted administrator access via local console")
    db().commit()
    click.echo("Administrator access enabled.")


if __name__ == "__main__":
    app.run(port=int(os.getenv("PORT", 5000)))
