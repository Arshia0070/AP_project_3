import tempfile
import unittest
from pathlib import Path

from app import app, db, init, one, sql, bucket, now, timedelta, InputError, new_id


class RelayTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        app.config.update(TESTING=True, DATABASE=str(Path(directory.name) / "test.db"))
        init()
        self.c = app.test_client()
        with app.app_context():
            for i, dept in enumerate(
                ["Design", "Design", "Engineering", "Marketing", "Operations"]
            ):
                sql(
                    "INSERT INTO users VALUES(?,?,?,?,?,?,?,?)",
                    1000 + i,
                    "Sam",
                    "Green",
                    str(i),
                    dept,
                    "-",
                    i == 4,
                    None,
                )
            db().commit()
        self.login(1000)
        self.post("/project", name="Board", members="1001,1002")
        self.url = "/board/1/task"
        self.payload = dict(
            name="Prototype",
            department="Design",
            priority="1",
            deadline="2030-01-01T10:00",
            status="To do",
            assignee=["1000"],
        )
        self.post(self.url, **self.payload)
        with app.app_context():
            self.tid = one("SELECT id FROM tasks")[0]
        self.edit = f"{self.url}/{self.tid}"

    def login(self, uid):
        with self.c.session_transaction() as s:
            s.update(uid=uid, csrf="token")

    def post(self, url, **data):
        with self.c.session_transaction() as s:
            data["csrf"] = s["csrf"]
        return self.c.post(url, data=data)

    def test_registration_login(self):
        self.post("/logout")
        self.c.get("/register")
        fields = dict(first="Mina", last="Shah", department="IT", password="mypassword")
        self.post("/register", email="bad", **fields)
        with app.app_context():
            self.assertEqual(one("SELECT count(*) FROM users")[0], 5)
        self.post("/register", email="test@example.com", **fields)
        with app.app_context():
            u = one("SELECT * FROM users WHERE email=?", "test@example.com")
            self.assertNotEqual(u["password_hash"], fields["password"])
            self.assertEqual(len(str(u["id"])), 4)
        self.post("/logout")
        self.c.get("/login")
        self.post("/login", username=u["id"], password="wrong")
        self.assertEqual(self.c.get("/").location, "/login")
        self.post("/login", username=u["id"], password="mypassword")
        self.assertEqual(self.c.get("/").status_code, 200)

    def test_member(self):
        self.login(1001)
        self.post(
            self.edit,
            **dict(self.payload, status="Review", join="1", assignee=["1002"]),
        )
        with app.app_context():
            self.assertEqual(one("SELECT status FROM tasks")[0], "Review")
            self.assertEqual(
                set(r[0] for r in sql("SELECT user FROM assignments")), {1000, 1001}
            )
        self.assertEqual(self.post(self.edit, delete="1").status_code, 403)
        self.assertEqual(self.post("/board/1/project", delete="1").status_code, 403)
        self.assertIn(b"Prototype", self.c.get("/?view=mine").data)

    def test_other_department(self):
        self.login(1002)
        self.assertIn(b"Read only", self.c.get("/board/1").data)
        self.assertEqual(self.post(self.edit, **self.payload).status_code, 403)
        self.post(self.url, **dict(self.payload, name="Code"))
        with app.app_context():
            self.assertEqual(
                one("SELECT department FROM tasks WHERE name='Code'")[0], "Engineering"
            )
            self.assertEqual(
                one(
                    "SELECT user FROM assignments JOIN tasks ON task=id WHERE name='Code'"
                )[0],
                1002,
            )

    def test_admin_and_outsider(self):
        self.login(1003)
        self.assertEqual(self.c.get("/board/1").status_code, 403)
        self.assertEqual(self.post(self.url, **self.payload).status_code, 403)
        self.login(1004)
        self.assertEqual(self.c.get("/board/1").status_code, 200)
        self.post("/board/1/project", name="Revised", leader="1001", members="1002")
        with app.app_context():
            self.assertEqual(one("SELECT leader FROM projects")[0], 1001)
            self.assertIsNone(one("SELECT * FROM assignments"))
        self.post("/board/1/project", delete="1")
        with app.app_context():
            for table in ("members", "tasks", "assignments", "projects"):
                self.assertIsNone(one(f"SELECT * FROM {table}"))
            self.assertIn(
                "Deleted", one("SELECT action FROM history ORDER BY id DESC")[0]
            )

    def test_shared_and_delete(self):
        self.post(self.edit, **dict(self.payload, department=""))
        self.login(1002)
        self.assertEqual(
            self.post(self.edit, **dict(self.payload, join="1")).status_code, 302
        )
        self.login(1000)
        self.post(self.edit, delete="1")
        with app.app_context():
            self.assertIsNone(one("SELECT * FROM assignments"))
            self.assertIsNone(one("SELECT * FROM tasks"))

    def test_invalid_input_and_csrf(self):
        self.assertEqual(self.c.post(self.edit, data={"delete": "1"}).status_code, 400)
        for change in [
            dict(priority="4"),
            dict(deadline="bad"),
            dict(assignee=["1003"]),
            dict(status="Lost"),
        ]:
            self.post(self.edit, **dict(self.payload, name="Invalid", **change))
        with app.app_context():
            self.assertEqual(one("SELECT name FROM tasks")[0], "Prototype")

    def test_id_capacity_and_time(self):
        for hours, expected in [(-1, "Overdue"), (5, "Next 24 hours"), (30, "Later")]:
            self.assertEqual(
                bucket({"deadline": (now() + timedelta(hours=hours)).isoformat()}),
                expected,
            )
        with app.app_context():
            for i in range(10, 100):
                sql(
                    "INSERT OR IGNORE INTO tasks(id,project,name,deadline) VALUES(?,1,'Test','2030-01-01')",
                    i,
                )
            with self.assertRaises(InputError):
                new_id("tasks", 10)


if __name__ == "__main__":
    unittest.main()
