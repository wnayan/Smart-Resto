# Smart-Resto Backend (FastAPI + MySQL)

Modular REST API backend for restaurant management, POS orders & billing, inventory, employee salary & advance-adjusted payments, and reporting.

## Quick Start

1. Create and activate a virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and configure `DATABASE_URL` and `JWT_SECRET_KEY`.
3. Run database migrations:
   ```powershell
   alembic upgrade head
   ```
4. Start the server:
   ```powershell
   uvicorn app.main:app --reload
   ```
5. Open Swagger UI at `http://localhost:8000/docs`.

## Run Tests

```powershell
pytest -v
```
