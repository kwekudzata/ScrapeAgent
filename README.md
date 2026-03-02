# 🌐 AI Web Scraping Agent

A full-stack AI-powered web scraping agent with a clean, developer-aesthetic UI. Enter any URL, describe what you're looking for, and get structured results back as JSON, Markdown, or plain text.

![Dark Theme](https://img.shields.io/badge/theme-dark-0d1117?style=flat-square)
![Python](https://img.shields.io/badge/python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.109-009688?style=flat-square&logo=fastapi&logoColor=white)

---

## ✨ Features

- **URL Scraping** — Visit any website and extract content
- **Query-Based Extraction** — Describe what you want; the agent finds matching content
- **Multiple Output Formats** — JSON, Markdown, or plain text
- **Rate Limiting** — Token-bucket rate limiter per domain
- **robots.txt Compliance** — Automatically respects robots.txt rules
- **Request Queue** — Concurrency-controlled async queue
- **Request History** — Browse and revisit past scrapes
- **Export** — Download history as JSON or CSV
- **Custom Headers** — Send custom HTTP headers with requests
- **Error Handling** — Graceful errors with clear messages
- **Dark Developer UI** — Monospace fonts, syntax highlighting, keyboard shortcuts

---

## 📁 Project Structure

```
AI AGENT/
├── backend/
│   ├── main.py              # FastAPI entry point & API routes
│   ├── scraper.py           # BeautifulSoup scraping engine
│   ├── rate_limiter.py      # Token-bucket rate limiter + robots.txt
│   ├── queue_manager.py     # Async request queue
│   ├── history.py           # JSON-file history storage
│   ├── models.py            # Pydantic request/response models
│   ├── config.py            # Environment-based settings
│   └── requirements.txt     # Python dependencies
├── frontend/
│   └── index.html           # Single-page app (HTML + Tailwind + JS)
├── .env.example             # Environment variable template
└── README.md                # This file
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+** — [Download](https://www.python.org/downloads/)
- **pip** — comes with Python
- A modern web browser

### 1. Clone / Navigate to the project

```bash
cd "c:\Users\obuba\Documents\All Projects\AI AGENT"
```

### 2. Set up environment variables

```bash
copy .env.example backend\.env
```

Edit `backend/.env` if you want to change rate limits, port, etc.

### 3. Install Python dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 4. Start the backend server

```bash
cd backend
python main.py
```

The API will be running at **http://localhost:8000**. Visit http://localhost:8000/docs for the interactive Swagger UI.

### 5. Open the frontend

Open `frontend/index.html` in your browser. You can either:

- **Double-click** the file to open it directly, or
- **Serve it** with a simple HTTP server:

```bash
cd frontend
python -m http.server 3000
```

Then visit **http://localhost:3000**.

---

## 🔌 API Endpoints

| Method   | Endpoint                 | Description               |
| -------- | ------------------------ | ------------------------- |
| `POST`   | `/api/scrape`            | Submit a scrape request   |
| `GET`    | `/api/history`           | List request history      |
| `GET`    | `/api/history/{id}`      | Get a single history item |
| `DELETE` | `/api/history`           | Clear history             |
| `GET`    | `/api/export/{format}`   | Export as `json` or `csv` |
| `GET`    | `/api/queue/status`      | Queue status              |
| `GET`    | `/api/rate-limit/status` | Rate limiter status       |

### Example: Scrape Request

```bash
curl -X POST http://localhost:8000/api/scrape \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://example.com",
    "query": "example domain",
    "output_format": "json"
  }'
```

---

## ⚙️ Environment Variables

| Variable               | Default                | Description                        |
| ---------------------- | ---------------------- | ---------------------------------- |
| `RATE_LIMIT_REQUESTS`  | `10`                   | Max requests per period per domain |
| `RATE_LIMIT_PERIOD`    | `60`                   | Rate limit period in seconds       |
| `MAX_CONCURRENT`       | `5`                    | Max concurrent scrape requests     |
| `HISTORY_FILE`         | `history.json`         | Path to history storage file       |
| `HOST`                 | `0.0.0.0`              | Server bind host                   |
| `PORT`                 | `8000`                 | Server bind port                   |
| `REQUEST_TIMEOUT`      | `30`                   | HTTP request timeout (seconds)     |
| `USER_AGENT`           | `WebScrapingAgent/1.0` | User-Agent string for requests     |

---

## ⌨️ Keyboard Shortcuts

| Shortcut         | Action         |
| ---------------- | -------------- |
| `Ctrl + Enter`   | Submit scrape  |

---

## 🚀 Deployment

### Backend (Render / Railway)

1. Push the `backend/` directory to a Git repository
2. Create a new **Web Service** on [Render](https://render.com) or [Railway](https://railway.app)
3. Set the build command: `pip install -r requirements.txt`
4. Set the start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
5. Add environment variables from `.env.example`

### Frontend (Vercel / Netlify)

1. Push the `frontend/` directory to a Git repository
2. Deploy as a **static site** on [Vercel](https://vercel.com) or [Netlify](https://netlify.com)
3. Update the `API_BASE` constant in `index.html` to point to your deployed backend URL

---

## 📜 License

MIT — use it however you like.
