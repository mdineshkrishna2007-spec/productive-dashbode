import tempfile
import unittest
from pathlib import Path

from app import create_app


class DaylightAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "test.sqlite3"
        self.app = create_app(database_path)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_dashboard_and_seed_data_are_served(self):
        page = self.client.get("/")
        self.addCleanup(page.close)
        state = self.client.get("/api/state")

        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Take Control of Your Time", page.data)
        self.assertEqual(state.status_code, 200)
        self.assertEqual(len(state.json["tasks"]), 6)
        self.assertEqual(len(state.json["habits"]), 4)
        self.assertEqual(len(state.json["goals"]), 3)

    def test_task_creation_and_completion_persist_in_sqlite(self):
        created = self.client.post(
            "/api/tasks",
            json={"title": "Write project brief", "category": "Work"},
        )

        self.assertEqual(created.status_code, 201)
        task = created.json["task"]
        self.assertEqual(task["title"], "Write project brief")
        self.assertFalse(task["done"])

        completed = self.client.patch(
            f"/api/tasks/{task['id']}",
            json={"done": True},
        )
        self.assertEqual(completed.status_code, 200)
        self.assertTrue(completed.json["task"]["done"])

        saved = self.client.get("/api/state").json["tasks"]
        saved_task = next(item for item in saved if item["id"] == task["id"])
        self.assertTrue(saved_task["done"])

    def test_task_validation_and_missing_task(self):
        missing_title = self.client.post("/api/tasks", json={"title": "   "})
        invalid_state = self.client.patch("/api/tasks/1", json={"done": "yes"})
        missing_task = self.client.patch("/api/tasks/9999", json={"done": True})
        invalid_json_shape = self.client.post("/api/tasks", json=["not", "an", "object"])

        self.assertEqual(missing_title.status_code, 400)
        self.assertEqual(invalid_state.status_code, 400)
        self.assertEqual(missing_task.status_code, 404)
        self.assertEqual(invalid_json_shape.status_code, 400)

    def test_habit_check_in_is_persisted_without_double_counting(self):
        habit = self.client.get("/api/state").json["habits"][0]
        self.assertTrue(habit["done"])
        original_streak = habit["streak"]

        unchecked = self.client.patch(
            f"/api/habits/{habit['id']}",
            json={"done": False},
        )
        checked = self.client.patch(
            f"/api/habits/{habit['id']}",
            json={"done": True},
        )

        self.assertEqual(unchecked.status_code, 200)
        self.assertTrue(checked.json["habit"]["done"])
        self.assertEqual(checked.json["habit"]["streak"], original_streak)

    def test_goal_creation_and_validation(self):
        created = self.client.post(
            "/api/goals",
            json={"name": "Run a 5K", "total": 5, "unit": "runs"},
        )
        invalid = self.client.post(
            "/api/goals",
            json={"name": "Learn piano", "total": 0, "unit": "lessons"},
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json["goal"]["current"], 0)
        self.assertEqual(invalid.status_code, 400)


if __name__ == "__main__":
    unittest.main()
