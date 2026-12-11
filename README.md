# Daylight

Daylight is a Flask application that serves the responsive productivity dashboard and stores tasks, habits, and goals in SQLite.

## Run locally on Windows

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The database is created as `daylight.sqlite3` beside `app.py` and is seeded with sample dashboard data on first run. Set the `PORT` environment variable to use a different port.

## Tests

```powershell
python -m unittest -v
```
