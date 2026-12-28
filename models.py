"""Public account data and project-scoped authorization rules."""

from dataclasses import dataclass
from sqlite3 import Row


@dataclass(frozen=True)
class User:
    id: int
    first: str
    last: str
    department: str

    @property
    def admin(self):
        return False

    @classmethod
    def load(cls, row):
        if row is None:
            return None
        kind = Admin if row["admin"] else Member
        return kind(row["id"], row["first"], row["last"], row["department"])


class Admin(User):
    @property
    def admin(self):
        return True


class Member(User):
    pass


@dataclass(frozen=True)
class Access:
    user: User
    project: Row

    @property
    def manager(self):
        return self.user.admin or self.user.id == self.project["leader"]

    def edits(self, task):
        return (
            self.manager
            or not task["department"]
            or self.user.department == task["department"]
        )
