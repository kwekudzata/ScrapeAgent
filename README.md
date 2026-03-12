# 🌐 AI Web Scraping Agent

A full-stack AI-powered web scraping agent with a clean, developer-first aesthetic. Enter a specific URL for targeted data extraction, or provide an open-ended goal and let the native Nanobot Agentic Orchestration take over. In Agentic Mode, the system autonomously searches the web via Tavily, dynamically selects the right tools (Playwright rendering vs. fast extraction), navigates pages, and synthesizes final answers using your preferred local or cloud LLMs.

Get structured results back as JSON, Markdown, or plain text. Fully supports voice input via Whisper, scheduled recurring scrapes, and SMS/WhatsApp delivery alerts.

![Dark Theme](https://img.shields.io/badge/theme-dark-0d1117?style=flat-square)
![Python](https://img.shields.io/badge/python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.109-009688?style=flat-square&logo=fastapi&logoColor=white)

---

## ✨ Features

- **URL Scraping** — Visit any website and extract content
- **Query-Based Extraction** — Describe what you want; the agent finds matching content
- **🧠 Agentic Mode (Nanobot)** — Autonomous web research. Give it a goal (e.g., "Trending AI news") and the agent uses Tavily to search the web, reads pages, and orchestrates the extraction natively.
- **Multiple Output Formats** — JSON, Markdown, or plain text
- **🎤 Voice Input (Whisper)** — Speak your task; OpenAI Whisper transcribes it and auto-fills the input field. Selectable models: tiny, base, small, medium, large
- **🤖 Ollama LLM Integration** — LLM-enhanced scraping and a chat interface for discussing scraped data. Auto-falls back to rule-based extraction when Ollama is unavailable
- **⏱️ Scheduled Scraping** — Create recurring scrape jobs with configurable intervals, start/stop controls, and live countdown timers
- **📱 SMS / WhatsApp Alerts** — Send scrape results to a phone number via Twilio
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
ScrapeAgent/
├── backend/
│   ├── main.py              # FastAPI entry point & API routes
│   ├── scraper.py           # BeautifulSoup scraping engine
│   ├── llm_agent.py         # Ollama LLM integration
│   ├── nanobot_bridge.py    # Integrates Nanobot AgentLoop & Custom Tools
│   ├── scheduler.py         # APScheduler-based recurring scrapes
│   ├── rate_limiter.py      # Token-bucket rate limiter + robots.txt
│   ├── queue_manager.py     # Async request queue
│   ├── history.py           # JSON-file history storage
│   ├── sms.py               # Twilio SMS / WhatsApp delivery
│   ├── models.py            # Pydantic request/response models
│   ├── config.py            # Environment-based settings
│   └── requirements.txt     # Python dependencies
├── frontend/
│   ├── index.html           # Landing page
│   ├── dashboard.html       # Main scraping dashboard
│   ├── voiceUI.html         # Voice input dashboard (Whisper)
│   └── docs.html            # API documentation page
├── .env.example             # Environment variable template
└── README.md                # This file.
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+** — [Download](https://www.python.org/downloads/)
- **pip** — comes with Python
- A modern web browser

### 1. Clone / Navigate to the project

```bash
cd "https://github.com/kwekudzata/ScrapeAgent"
```

### 2. Set up environment variables

```bash
copy .env.example backend\.env
```

Edit `backend/.env` to include your API keys. For **Agentic Mode**, you must configure:
- Your `TAVILY_API_KEY` (for web search)
- You must have Nanobot initialized on your machine (`nanobot onboard`). The bridge reads your LLM configuration directly from `~/.nanobot/config.json`.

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

### Core Scraping

| Method   | Endpoint                 | Description               |
| -------- | ------------------------ | ------------------------- |
| `POST`   | `/api/scrape`            | Submit a scrape request   |
| `GET`    | `/api/history`           | List request history      |
| `GET`    | `/api/history/{id}`      | Get a single history item |
| `DELETE` | `/api/history/{id}`      | Delete a history item     |
| `DELETE` | `/api/history`           | Clear all history         |
| `GET`    | `/api/export/{format}`   | Export as `json` or `csv` |
| `GET`    | `/api/queue/status`      | Queue status              |
| `GET`    | `/api/rate-limit/status` | Rate limiter status       |

### Voice Input (Whisper)

| Method | Endpoint              | Description                                      |
| ------ | --------------------- | ------------------------------------------------ |
| `POST` | `/api/transcribe`     | Upload audio file → Whisper transcription → text |
| `GET`  | `/api/whisper/models` | List available Whisper models + default           |

### Ollama / LLM

| Method | Endpoint                  | Description                              |
| ------ | ------------------------- | ---------------------------------------- |
| `GET`  | `/api/ollama/status`      | Check Ollama connection + available models |
| `POST` | `/api/scrape/intelligent` | LLM-enhanced scraping (auto-fallback)    |
| `POST` | `/api/chat`               | Chat with the LLM about scraped data     |

### Agentic Mode (Nanobot)

| Method | Endpoint                  | Description                              |
| ------ | ------------------------- | ---------------------------------------- |
| `GET`  | `/agentic/status`         | Check bridge/LLM/tool status             |
| `POST` | `/agentic/search`         | Execute an autonomous goal-driven search |
| `POST` | `/agentic/chat`           | Chat about the agent's findings          |

### Scheduling

| Method   | Endpoint                            | Description              |
| -------- | ----------------------------------- | ------------------------ |
| `POST`   | `/api/schedule/create`              | Create a scheduled task  |
| `GET`    | `/api/schedule/list`                | List all schedules       |
| `GET`    | `/api/schedule/{id}`                | Get schedule details     |
| `POST`   | `/api/schedule/stop/{id}`           | Stop a schedule          |
| `POST`   | `/api/schedule/stop/all`            | Stop all schedules       |
| `GET`    | `/api/schedule/results/{id}`        | Get schedule results     |
| `DELETE` | `/api/schedule/results/{id}`        | Clear schedule results   |
| `DELETE` | `/api/schedule/{id}`                | Delete a schedule        |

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

### Example: Voice Transcription

```bash
curl -X POST http://localhost:8000/api/transcribe \
  -F "audio=@recording.webm" \
  -F "model=base"
```

---

## ⚙️ Environment Variables

| Variable               | Default                      | Description                        |
| ---------------------- | ---------------------------- | ---------------------------------- |
| `RATE_LIMIT_REQUESTS`  | `10`                         | Max requests per period per domain |
| `RATE_LIMIT_PERIOD`    | `60`                         | Rate limit period in seconds       |
| `MAX_CONCURRENT`       | `5`                          | Max concurrent scrape requests     |
| `TAVILY_API_KEY`       | —                            | Tavily API Key for Agentic search  |
| `NANOBOT_WORKSPACE`    | `./nanobot_workspace`        | Workspace for Agent data/memory    |
| `NANOBOT_MAX_ITERATIONS`| `20`                        | Max loops for the agent            |
| `HISTORY_FILE`         | `history.json`               | Path to history storage file       |
| `HOST`                 | `0.0.0.0`                    | Server bind host                   |
| `PORT`                 | `8000`                       | Server bind port                   |
| `REQUEST_TIMEOUT`      | `30`                         | HTTP request timeout (seconds)     |
| `USER_AGENT`           | `WebScrapingAgent/1.0`       | User-Agent string for requests     |
| `WHISPER_MODEL`        | `base`                       | Default Whisper model for voice input |
| `OLLAMA_BASE_URL`      | `http://localhost:11434`     | Ollama API base URL                |
| `OLLAMA_MODEL`         | `qwen3.5:cloud`              | Default Ollama model               |
| `OLLAMA_TIMEOUT`       | `300`                        | Ollama request timeout (seconds)   |
| `TWILIO_ACCOUNT_SID`   | —                            | Twilio account SID for SMS         |
| `TWILIO_AUTH_TOKEN`    | —                            | Twilio auth token                  |
| `TWILIO_PHONE_NUMBER`  | —                            | Twilio sender phone number         |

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
