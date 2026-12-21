# DesiMeme AI Backend

## Setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

API:
- `GET /` — basic status
- `GET /health` — health check
- `POST /api/generate` — demo generation endpoint

Swagger docs: http://localhost:8000/docs
