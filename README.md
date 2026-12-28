# Relay

I built Relay for my university Advanced Programming course. Teams can organize tasks on a Kanban board, assign work across departments, and track changes in an activity log. Flask checks permissions for each action, and SQLite stores project memberships and task assignments.

![Relay demo showing the Website redesign board with tasks grouped by status](board.png)

Relay runs locally with Python 3.10+ and Flask. The interface supports Unicode names and task text. All dates and times use UTC.

## Quick start

From the repository root on macOS or Linux, run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python demo.py
```

On Windows PowerShell, use

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe demo.py
```

Open http://127.0.0.1:5000 and sign in with **1200** and **relay-demo**. The first launch seeds an isolated demo.db. Changes persist across restarts.

| ID | Demo role |
| --- | --- |
| 1200 | Maya, project leader |
| 1202 | Eva, Design member |
| 1201 | Owen, Engineering member |
| 1205 | Noah, administrator |

All demo accounts use the same password. Keep the demo local.

## Start with an empty workspace

Stop the demo with Ctrl+C and run `python app.py` with the virtual environment active. On Windows substitute `.venv\Scripts\python.exe` for `python`. The app creates relay.db. Register and keep the four-digit ID shown beside your profile. Use that ID and your password to sign in again.

To appoint an administrator, run `python -m flask --app app promote` locally and enter a registered ID and private contact number. Passwords and administrator phone numbers are stored as salted scrypt hashes. The phone number cannot be retrieved. No administrator is created automatically in the empty workspace.

## Working with boards

1. Choose **New project**, enter its name and any registered member IDs. A regular creator leads the project. An administrator chooses a leader. Use the sliders beside the project title to rename it, change membership or delete it. Removing a member clears that person's assignments in this project.
2. Select **Add task** or the plus sign in a column. Set a deadline, priority and status. Leaders and administrators can select multiple assignees and a department. All departments allows every project member to edit. Other members create tasks in their own department and are assigned automatically.
3. Open a card to change its status or details. Members can edit their own department's tasks and shared tasks, and can add only themselves. Other departments are read-only. Only leaders and administrators can delete tasks. Deletion requires confirmation.
4. Use **My tasks** for assignments across projects. Search by title, description, department or #ID. Press / to focus search. Filter by priority or deadline. Time groups include completed tasks and are calculated on page load. Refresh for current deadlines or changes by teammates. Sorting applies within each status, with either priority or deadline first.
5. **Activity** records sign-ins, sign-outs, registration and data changes with UTC timestamps. Users see their own events and those of current projects. Administrators see all events.

## Design and verification

- app.py handles requests, validation, sessions, access decorators and transactions. models.py defines public user types and project permissions. schema.sql stores memberships and assignments separately, with cascading deletes. The audit log survives deletion.
- Four-digit user IDs allow 9,000 accounts. Two-digit task IDs allow 90 active tasks across all projects. Deleted task IDs can be reused. Project IDs auto-increment.
- Run `python -m unittest -v` in the activated environment. Tests use temporary databases.
- The built-in server is for local use. By default sessions expire on server restart. RELAY_SECRET can supply a persistent secret. RELAY_DB and PORT override the default database path and port for app.py. Keep the database private.
- Inter and Lucide are bundled locally. Their licenses are in static/. All cover illustrations are SVG files.
