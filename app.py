import os
import sqlite3
from datetime import date
from pathlib import Path

from flask import Flask, g, jsonify, request, send_file


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATABASE = BASE_DIR / "daylight.sqlite3"

DEFAULT_TASKS = [
    ("Finalize the Q3 product roadmap", "Product", "10:30 AM", "purple", 0),
    ("Send over the design feedback", "Design", "11:45 AM", "mint", 0),
    ("Review weekly team updates", "Team", "1:00 PM", "peach", 1),
    ("Prepare notes for the client call", "Work", "2:30 PM", "purple", 0),
    ("Take a proper lunch break", "Personal", "12:15 PM", "mint", 0),
    ("Read a chapter before bed", "Personal", "8:00 PM", "peach", 0),
]
DEFAULT_HABITS = [
    ("Morning movement", "🏃", 6, 1),
    ("Read for 20 minutes", "📚", 12, 0),
    ("Plan tomorrow", "📝", 3, 0),
    ("Drink enough water", "💧", 8, 1),
]
DEFAULT_GOALS = [
    ("Deep work sessions", 8, 12, "sessions"),
    ("Read 4 books", 2, 4, "books"),
    ("Move every day", 16, 20, "days"),
]


def init_db(database_path):
    database_path = Path(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 100),
                category TEXT NOT NULL CHECK(length(category) BETWEEN 1 AND 24),
                task_time TEXT NOT NULL,
                color TEXT NOT NULL DEFAULT 'purple',
                done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS habits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                emoji TEXT NOT NULL,
                streak INTEGER NOT NULL DEFAULT 0 CHECK(streak >= 0),
                last_completed_date TEXT,
                done_today INTEGER NOT NULL DEFAULT 0 CHECK(done_today IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 100),
                current INTEGER NOT NULL DEFAULT 0 CHECK(current >= 0),
                total INTEGER NOT NULL CHECK(total > 0),
                unit TEXT NOT NULL CHECK(length(unit) BETWEEN 1 AND 24)
            );
            """
        )
        if connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0:
            connection.executemany(
                """
                INSERT INTO tasks (title, category, task_time, color, done)
                VALUES (?, ?, ?, ?, ?)
                """,
                reversed(DEFAULT_TASKS),
            )
        if connection.execute("SELECT COUNT(*) FROM habits").fetchone()[0] == 0:
            today = date.today().isoformat()
            connection.executemany(
                """
                INSERT INTO habits (name, emoji, streak, last_completed_date, done_today)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (name, emoji, streak, today if done else None, done)
                    for name, emoji, streak, done in DEFAULT_HABITS
                ],
            )
        if connection.execute("SELECT COUNT(*) FROM goals").fetchone()[0] == 0:
            connection.executemany(
                """
                INSERT INTO goals (name, current, total, unit)
                VALUES (?, ?, ?, ?)
                """,
                DEFAULT_GOALS,
            )
    connection.close()


def task_to_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "category": row["category"],
        "time": row["task_time"],
        "color": row["color"],
        "done": bool(row["done"]),
    }


def habit_to_dict(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "emoji": row["emoji"],
        "streak": row["streak"],
        "done": bool(
            row["done_today"]
            and row["last_completed_date"] == date.today().isoformat()
        ),
    }


def goal_to_dict(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "current": row["current"],
        "total": row["total"],
        "unit": row["unit"],
    }


def create_app(database_path=None):
    app = Flask(__name__)
    app.config["DATABASE"] = str(database_path or DEFAULT_DATABASE)
    init_db(app.config["DATABASE"])

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    @app.get("/")
    def index():
        return send_file(BASE_DIR / "index.html")

    @app.get("/api/state")
    def get_state():
        connection = get_db()
        tasks = connection.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()
        habits = connection.execute("SELECT * FROM habits ORDER BY id").fetchall()
        goals = connection.execute("SELECT * FROM goals ORDER BY id").fetchall()
        return jsonify(
            tasks=[task_to_dict(row) for row in tasks],
            habits=[habit_to_dict(row) for row in habits],
            goals=[goal_to_dict(row) for row in goals],
        )

    @app.post("/api/tasks")
    def create_task():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="A JSON object is required."), 400
        title = data.get("title")
        category = data.get("category") or "Personal"
        task_time = data.get("time") or "Anytime"
        if not isinstance(title, str) or not title.strip():
            return jsonify(error="Task title is required."), 400
        if len(title.strip()) > 100:
            return jsonify(error="Task title must be 100 characters or fewer."), 400
        if not isinstance(category, str) or not category.strip() or len(category.strip()) > 24:
            return jsonify(error="Category must be between 1 and 24 characters."), 400
        if not isinstance(task_time, str) or len(task_time) > 40:
            return jsonify(error="Task time must be 40 characters or fewer."), 400

        connection = get_db()
        cursor = connection.execute(
            """
            INSERT INTO tasks (title, category, task_time, color, done)
            VALUES (?, ?, ?, 'purple', 0)
            """,
            (title.strip(), category.strip(), task_time.strip()),
        )
        connection.commit()
        row = connection.execute("SELECT * FROM tasks WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return jsonify(task=task_to_dict(row)), 201

    @app.patch("/api/tasks/<int:task_id>")
    def update_task(task_id):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="A JSON object is required."), 400
        done = data.get("done")
        if not isinstance(done, bool):
            return jsonify(error="A boolean 'done' value is required."), 400

        connection = get_db()
        cursor = connection.execute(
            "UPDATE tasks SET done = ? WHERE id = ?", (int(done), task_id)
        )
        if cursor.rowcount == 0:
            connection.rollback()
            return jsonify(error="Task not found."), 404
        connection.commit()
        row = connection.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return jsonify(task=task_to_dict(row))

    @app.patch("/api/habits/<int:habit_id>")
    def update_habit(habit_id):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="A JSON object is required."), 400
        done = data.get("done")
        if not isinstance(done, bool):
            return jsonify(error="A boolean 'done' value is required."), 400

        connection = get_db()
        today = date.today().isoformat()
        if done:
            cursor = connection.execute(
                """
                UPDATE habits
                SET streak = CASE WHEN last_completed_date = ? THEN streak ELSE streak + 1 END,
                    last_completed_date = ?,
                    done_today = 1
                WHERE id = ?
                """,
                (today, today, habit_id),
            )
        else:
            cursor = connection.execute(
                "UPDATE habits SET done_today = 0 WHERE id = ?",
                (habit_id,),
            )
        if cursor.rowcount == 0:
            connection.rollback()
            return jsonify(error="Habit not found."), 404
        connection.commit()
        row = connection.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
        return jsonify(habit=habit_to_dict(row))

    @app.post("/api/goals")
    def create_goal():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="A JSON object is required."), 400
        name = data.get("name")
        unit = data.get("unit") or "steps"
        total = data.get("total")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            return jsonify(error="Goal name must be between 1 and 100 characters."), 400
        if not isinstance(unit, str) or not unit.strip() or len(unit.strip()) > 24:
            return jsonify(error="Goal unit must be between 1 and 24 characters."), 400
        if isinstance(total, bool) or not isinstance(total, int) or total < 1:
            return jsonify(error="Goal target must be a positive whole number."), 400

        connection = get_db()
        cursor = connection.execute(
            "INSERT INTO goals (name, current, total, unit) VALUES (?, 0, ?, ?)",
            (name.strip(), total, unit.strip()),
        )
        connection.commit()
        row = connection.execute("SELECT * FROM goals WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return jsonify(goal=goal_to_dict(row)), 201

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )
