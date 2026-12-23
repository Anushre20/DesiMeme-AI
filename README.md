# 🇮🇳 DesiMeme AI

**Turn your thoughts into desi memes and stickers with AI!**

DesiMeme AI is an AI-powered meme and sticker generator that transforms everyday thoughts, prompts, and images into funny, relatable, and shareable desi content. Generate witty captions, create custom stickers with transparent backgrounds, and share your creations instantly.

## ✨ Features

- **AI Meme Captions** – Generate 5 funny and relatable captions using Google Gemini.
- **Generate More** – Get another batch of 5 unique captions without repeating previous ones.
- **AI Sticker Generator** – Turn images into custom stickers with automatic background removal.
- **Transparent PNGs** – Download stickers with transparent backgrounds, ready to share.
- **Image Upload** – Upload your own images to create personalized stickers.
- **Universal Share** – Share generated memes and stickers through your device's native share menu.
- **Responsive UI** – Clean, interactive, and mobile-friendly interface with a desi touch.
- **Error Handling** – Request timeouts and user-friendly error messages for a smoother experience.

## 🛠️ Tech Stack

| Frontend | Backend | AI & Image Processing | Deployment |
|---|---|---|---|
| React | FastAPI | Google Gemini API | Vercel |
| TypeScript | Python | ONNX Runtime | Render |
| Vite | REST APIs | NumPy, Pillow | GitHub |

## 🚀 Getting Started

### Prerequisites

- Node.js and npm
- Python 3.12+
- Google Gemini API key

### 1. Clone the Repository

```bash
git clone https://github.com/Anushre20/DesiMeme-AI.git
cd DesiMeme-AI
```

### 2. Setup Backend

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file inside the `backend` directory:

```env
AI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.0-flash
FRONTEND_URL=http://localhost:5173
CUTOUT_MODEL=u2netp
```

Start the backend:

```bash
python -m uvicorn app.main:app --reload --port 8000
```

Backend API: `http://localhost:8000`

API documentation: `http://localhost:8000/docs`

### 3. Setup Frontend

Open a new terminal:

```bash
cd frontend
npm install
```

Create a `.env` file inside the `frontend` directory:

```env
VITE_API_BASE_URL=http://localhost:8000
```

Start the frontend:

```bash
npm run dev
```

Open `http://localhost:5173` in your browser.

## 🌐 Deployment

- **Frontend:** Deploy the `frontend` directory on [Vercel](https://vercel.com).
- **Backend:** Deploy the `backend` directory on [Render](https://render.com).

Configure the following environment variables:

**Render**
- `AI_API_KEY`
- `GEMINI_MODEL`
- `FRONTEND_URL` — your deployed frontend origin

**Vercel**
- `VITE_API_BASE_URL` — your deployed backend URL

Never expose your Gemini API key in frontend code.

## 📁 Project Structure

```text
DesiMeme-AI/
├── frontend/       # React + TypeScript + Vite
├── backend/
│   ├── app/        # FastAPI application and services
│   ├── assets/     # Bundled background-removal model
│   ├── tests/      # Backend tests
│   └── requirements.txt
└── README.md
```

## 🧪 Testing

```bash
cd backend
.venv/bin/python -m pytest tests -q

cd ../frontend
npm run build
```

## 💡 Vision

Making meme creation effortless, creative, and uniquely desi — one prompt at a time.

## 👩‍💻 Author

**Anupama**  
[GitHub](https://github.com/Anushre20)

---

*Built with ❤️ for the internet's desi meme culture.*
