# Smart-Resto Desktop Application (Admin & Cashier)

Standalone PySide6 (Qt6) desktop client for the Smart-Resto FastAPI backend.

## Run

1. Ensure the backend server is running (`http://localhost:8000`).
2. From `d:\Projects\smart-resto\desktop`:
   ```powershell
   ..\.venv\Scripts\python.exe main.py
   ```
   *(Or install `pip install -r requirements.txt` into a dedicated desktop virtualenv and run `python main.py`.)*

## Run Tests

```powershell
..\.venv\Scripts\pytest.exe -v
```
