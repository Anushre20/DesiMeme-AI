# DesiMeme AI

A starter project for an AI-powered desi meme and sticker generator.

## Run frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Frontend: http://localhost:5173

## Run backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Backend: http://localhost:8000  
API docs: http://localhost:8000/docs

## Current status

The frontend and backend are separate and connected. Generation currently returns demo captions.
Next: replace the placeholder service with AI understanding, template retrieval, image rendering, and sticker export.
