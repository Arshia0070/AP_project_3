"""Start Relay with an isolated, persistent set of sample projects."""

import os
from pathlib import Path
from datetime import timedelta

os.environ["RELAY_DB"] = str(Path(__file__).with_name("demo.db"))
from app import app, db, sql, one, now, STAGES, generate_password_hash


def seed():
    if one("SELECT 1 FROM users"):
        return
    password = generate_password_hash("relay-demo")
    for i, (name, dept) in enumerate(
        [
            ("Maya Chen", "Design"),
            ("Owen Fox", "Engineering"),
            ("Eva Park", "Design"),
            ("Leo Ruiz", "Marketing"),
            ("Ava Shah", "Engineering"),
            ("Noah Kim", "Operations"),
        ]
    ):
        sql(
            "INSERT INTO users VALUES(?,?,?,?,?,?,?,?)",
            1200 + i,
            *name.split(),
            f"user{i}@example.org",
            dept,
            password,
            int(i == 5),
            generate_password_hash("5550100") if i == 5 else None,
        )
    for title in ["Website redesign", "Mobile app", "Brand identity", "Marketing"]:
        pid = sql("INSERT INTO projects(name,leader) VALUES(?,1200)", title).lastrowid
        for uid in range(1200, 1205):
            sql("INSERT INTO members VALUES(?,?)", pid, uid)
    cards = [
        (
            "Explore visual directions",
            "Collect inspiration for the new homepage and color palette.",
            0,
            1,
            1,
            1,
            "02",
        ),
        (
            "Audit existing content",
            "Flag outdated pages and gaps in the current sitemap.",
            0,
            2,
            4,
            0,
            "3",
        ),
        ("Update footer links", "", 0, 3, 7, 0, "1"),
        (
            "Build navigation component",
            "Add responsive menus and keyboard support.",
            1,
            1,
            -1,
            0,
            "14",
        ),
        (
            "Design system refresh",
            "Define spacing, typography and color tokens.",
            1,
            2,
            2,
            2,
            "02",
        ),
        ("Write landing page copy", "", 1, 3, 5, 0, "3"),
        (
            "Mobile wireframes",
            "Check the signup flow on smaller screens.",
            2,
            1,
            0.5,
            0,
            "2",
        ),
        (
            "Review accessibility",
            "Verify contrast and focus states on the main pages.",
            2,
            2,
            3,
            0,
            "04",
        ),
        (
            "User interviews",
            "Summarize key findings from the discovery sessions.",
            3,
            2,
            -2,
            3,
            "03",
        ),
        ("Project kickoff", "Agree on scope and milestones.", 3, 3, -4, 0, "0"),
        ("Sketch onboarding flow", "", 0, 2, 4, 0, "2"),
        ("Prepare logo variations", "", 1, 2, 3, 0, "0"),
        ("Draft launch email", "", 2, 1, 2, 0, "3"),
    ]
    for i, (title, desc, stage, priority, days, cover, team) in enumerate(cards):
        pid = max(1, i - 8)
        tid = 24 + i
        dept = one("SELECT department FROM users WHERE id=?", 1200 + int(team[0]))[0]
        sql(
            """INSERT INTO tasks(id,project,name,description,status,priority,deadline,cover,department,created)
               VALUES(?,?,?,?,?,?,?,?,?,datetime('now','-7 days'))""",
            tid,
            pid,
            title,
            desc,
            STAGES[stage],
            priority,
            (now() + timedelta(days=days)).isoformat(timespec="minutes"),
            cover,
            dept,
        )
        for u in team:
            sql("INSERT INTO assignments VALUES(?,?)", tid, 1200 + int(u))
        sql(
            "INSERT INTO history(actor,project,action) VALUES(1200,?,?)",
            pid,
            f"Created #{tid} {title}",
        )
    db().commit()


if __name__ == "__main__":
    with app.app_context():
        seed()
    app.run(port=int(os.getenv("PORT", 5000)))
