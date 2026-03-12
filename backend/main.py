"""FastAPI application — AI Web Scraping Agent backend."""

from __future__ import annotations

import asyncio
import sys
import logging
import io

# Force stdout/stderr to utf-8 to prevent Windows charmap errors on emojis (like 🎓)
if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', line_buffering=True)
if sys.stderr.encoding.lower() != 'utf-8':
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', line_buffering=True)

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import os
import tempfile
import time

from fastapi import FastAPI, HTTPException, Query, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles


from config import settings
from models import (
    OutputFormat, ScrapeRequest, ScrapeResponse,
    ScheduleRequest, ScheduleSummary,
    IntelligentScrapeRequest, ChatRequest, ChatResponse,
    AgenticGoalRequest, AgenticResponse,
)
from scheduler import schedule_manager
from scraper import scrape, scrape_intelligent
from llm_agent import OllamaAgent
from rate_limiter import rate_limiter, robots_checker
from queue_manager import queue_manager
from history import history_manager
from sms import send_message
import threading
from nanobot_bridge import NanobotBridge

# Global variable for automation task
automation_task: asyncio.Task | None = None

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s",
)
logger = logging.getLogger(__name__)

async def run_scrape_once(request: ScrapeRequest) -> ScrapeResponse:
    """Run one scrape request end-to-end and return the API response payload."""
    # Check robots.txt
    allowed = await robots_checker.is_allowed(request.url, settings.USER_AGENT)
    if not allowed:
        response = ScrapeResponse(
            url=str(request.url),
            query=request.query,
            output_format=request.output_format,
            status="error",
            error=f"Blocked by robots.txt: {request.url}",
        )
        history_manager.add(response)
        return response

    # Rate limit
    await rate_limiter.acquire(str(request.url))

    # Execute scrape through the queue
    async def _do_scrape():
        return await scrape(request)

    result = await queue_manager.submit(_do_scrape)

    # Build response
    response = ScrapeResponse(
        url=str(request.url),
        query=request.query,
        output_format=request.output_format,
        **result,
    )

    # Save to history
    history_manager.add(response)

    # Send Alert if requested
    if request.target_phone_number and response.status == "success" and response.formatted_result:
        threading.Thread(
            target=send_message,
            args=(request.target_phone_number, response.formatted_result, request.delivery_method),
            daemon=True
        ).start()

    return response


async def delayed_scrape(request: ScrapeRequest) -> ScrapeResponse:
    """Wait for the selected interval, then run a single scrape."""
    interval = request.interval_minutes or 0
    logger.info(f"Delaying scrape for {interval} minute(s)")
    await asyncio.sleep(interval * 60)
    return await run_scrape_once(request)

# ── App ──────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="AI Web Scraping Agent",
    description="Visit any URL, extract targeted information, and return structured results.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Global LLM agent instance
ollama_agent = OllamaAgent()

# Global Nanobot bridge instance
nanobot_bridge = NanobotBridge()


@app.on_event("startup")
async def startup_event():
    schedule_manager.start()
    # Test Ollama connection (non-blocking — logs result)
    status = await ollama_agent.test_connection()
    if status["connected"]:
        logger.info(f"Ollama ready: {status['active_model']}")
    else:
        logger.warning("Ollama not available — LLM features will be disabled")

    # Initialize Nanobot bridge (non-blocking)
    try:
        await nanobot_bridge.initialize()
        if nanobot_bridge.is_ready:
            logger.info("Nanobot bridge ready")
        else:
            logger.warning("Nanobot bridge failed: %s", nanobot_bridge.error)
    except Exception as exc:
        logger.warning("Nanobot bridge init error: %s", exc)


@app.on_event("shutdown")
async def shutdown_event():
    schedule_manager.shutdown()


# Mount frontend static files
frontend_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))
app.mount("/static", StaticFiles(directory=frontend_path), name="static")
app.mount("/images", StaticFiles(directory=os.path.join(frontend_path, "images")), name="images")

# Serve specific HTML files at root for convenience
@app.get("/dashboard.html")
async def serve_dashboard():
    from fastapi.responses import FileResponse
    return FileResponse(os.path.join(frontend_path, "dashboard.html"))

@app.get("/voiceUI.html")
async def serve_voice_ui():
    from fastapi.responses import FileResponse
    return FileResponse(os.path.join(frontend_path, "voiceUI.html"))

@app.get("/index.html")
async def serve_home():
    from fastapi.responses import FileResponse
    return FileResponse(os.path.join(frontend_path, "index.html"))

@app.get("/docs.html")
@app.get("/docs")
async def serve_docs():
    from fastapi.responses import FileResponse
    return FileResponse(os.path.join(frontend_path, "docs.html"))

# ── Endpoints ────────────────────────────────────────────────────────────────


@app.get("/")
async def root():
    return {
        "name": "AI Web Scraping Agent",
        "version": "1.0.0",
        "endpoints": {
            "POST /api/scrape": "Submit a scrape request",
            "GET /api/history": "List request history",
            "GET /api/history/{id}": "Get a single history item",
            "DELETE /api/history": "Clear history",
            "GET /api/export/{format}": "Export history (json or csv)",
            "GET /api/queue/status": "Queue status",
            "GET /api/rate-limit/status": "Rate limiter status",
        },
    }


@app.post("/api/scrape", response_model=ScrapeResponse)
async def scrape_url(request: ScrapeRequest):
    """Submit a URL for scraping with a specific query."""

    logger.info(f"Scrape request: {request.url} | query: {request.query!r}")
    global automation_task
    if request.interval_minutes:
        if automation_task and not automation_task.done():
            automation_task.cancel()
        automation_task = asyncio.create_task(delayed_scrape(request))
        try:
            response = await automation_task
        except asyncio.CancelledError:
            raise HTTPException(status_code=409, detail="Scheduled scrape was canceled")
        finally:
            automation_task = None
    else:
        response = await run_scrape_once(request)

    logger.info(f"Scrape complete: {response.status} ({response.duration_ms}ms)")
    return response


@app.get("/api/history")
async def list_history(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    """List scrape history with pagination."""
    items = history_manager.list_all(limit=limit, offset=offset)
    return {
        "items": items,
        "total": history_manager.count(),
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/history/{item_id}")
async def get_history_item(item_id: str):
    """Get a single history item by ID."""
    item = history_manager.get_by_id(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="History item not found")
    return item


@app.delete("/api/history/{item_id}")
async def delete_history_item(item_id: str):
    """Delete a single history item by ID."""
    deleted = history_manager.delete_by_id(item_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="History item not found")
    return {"message": f"Deleted history item {item_id}"}


@app.delete("/api/history")
async def clear_history():
    """Clear all history."""
    count = history_manager.clear()
    return {"message": f"Cleared {count} history items"}


@app.get("/api/export/{fmt}")
async def export_history(fmt: str):
    """Export history as JSON or CSV."""
    if fmt == "json":
        content = history_manager.export_json()
        return PlainTextResponse(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=history.json"},
        )
    elif fmt == "csv":
        content = history_manager.export_csv()
        return PlainTextResponse(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=history.csv"},
        )
    else:
        raise HTTPException(status_code=400, detail="Format must be 'json' or 'csv'")


@app.get("/api/queue/status")
async def queue_status():
    """Get current queue status."""
    return queue_manager.get_status()


@app.get("/api/rate-limit/status")
async def rate_limit_status():
    """Get rate limiter status per domain."""
    return rate_limiter.get_status()


@app.delete("/api/automation")
async def stop_automation():
    """Stop any running automated scraping."""
    global automation_task
    if automation_task and not automation_task.done():
        automation_task.cancel()
        automation_task = None
        return {"message": "Automation stopped"}
    automation_task = None
    return {"message": "No automation running"}


@app.post("/api/schedule/create")
async def create_schedule(request: ScheduleRequest):
    """Create a new scheduled task"""
    schedule_id = schedule_manager.create_schedule(request)
    return {
        "schedule_id": schedule_id,
        "status": "created",
        "next_run": schedule_manager.get_schedule(schedule_id).next_run
    }

@app.get("/api/schedule/list")
async def list_schedules(active_only: bool = True):
    """List all schedules"""
    schedules = schedule_manager.list_schedules(active_only)
    
    # Needs to match frontend expectation: data.active_schedules
    summary_list = [
        ScheduleSummary(
            id=s.id,
            url=s.url,
            query=s.task,
            interval=s.interval,
            next_run=s.next_run,
            runs_completed=s.runs_completed,
            status=s.status
        ).dict() for s in schedules
    ]
    return {"active_schedules": summary_list}

@app.get("/api/schedule/{schedule_id}")
async def get_schedule(schedule_id: str):
    """Get detailed schedule info"""
    schedule = schedule_manager.get_schedule(schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return schedule

@app.post("/api/schedule/stop/all")
async def stop_all_schedules():
    """Stop all active schedules"""
    for schedule_id in list(schedule_manager.schedules.keys()):
        await schedule_manager.stop_schedule(schedule_id)
    return {"status": "all schedules stopped"}

@app.post("/api/schedule/stop/{schedule_id}")
async def stop_schedule(schedule_id: str):
    """Stop a schedule"""
    await schedule_manager.stop_schedule(schedule_id)
    return {"status": "stopped", "schedule_id": schedule_id}

@app.get("/api/schedule/results/{schedule_id}")
async def get_results(schedule_id: str, limit: int = 10):
    """Get results for a schedule"""
    schedule = schedule_manager.get_schedule(schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    # Return last 'limit' results
    return schedule.results[-limit:]

@app.delete("/api/schedule/results/{schedule_id}")
async def clear_results_endpoint(schedule_id: str):
    """Clear all results for a schedule"""
    schedule_manager.clear_results(schedule_id)
    return {"status": "results cleared"}

@app.delete("/api/schedule/{schedule_id}")
async def delete_schedule(schedule_id: str):
    """Permanently delete a schedule"""
    await schedule_manager.stop_schedule(schedule_id)
    if schedule_id in schedule_manager.schedules:
        del schedule_manager.schedules[schedule_id]
    return {"status": "deleted"}


# ── Ollama / LLM Endpoints ──────────────────────────────────────────────────


@app.get("/api/ollama/status")
async def ollama_status():
    """Check Ollama connection and return available models."""
    return await ollama_agent.test_connection()


@app.post("/api/scrape/intelligent")
async def scrape_intelligent_endpoint(request: IntelligentScrapeRequest):
    """Scrape a URL with LLM-enhanced extraction (auto-fallback to rule-based)."""
    logger.info(f"Intelligent scrape: {request.url} | query: {request.query!r} | llm={request.use_llm}")

    result = await scrape_intelligent(
        url=request.url,
        query=request.query,
        render_js=request.render_js,
        output_format_str=request.output_format.value,
    )

    if result["status"] == "error":
        raise HTTPException(status_code=500, detail=result["error"])

    # Send SMS/WhatsApp alert if requested
    if request.target_phone_number and result["status"] == "success" and result.get("formatted_result"):
        threading.Thread(
            target=send_message,
            args=(request.target_phone_number, result["formatted_result"], request.delivery_method),
            daemon=True
        ).start()

    return result


@app.post("/api/chat", response_model=ChatResponse)
async def chat_with_llm(request: ChatRequest):
    """Chat with the LLM about scraped data."""
    if not ollama_agent.is_available():
        raise HTTPException(status_code=503, detail="Ollama is not available")

    reply = await ollama_agent.chat_mode(request.message, request.context)
    return ChatResponse(reply=reply, model_used=ollama_agent.model)


# ── Whisper / Voice-to-Text Endpoints ───────────────────────────────────────

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large"]


@app.get("/api/whisper/models")
async def whisper_models():
    """Return available Whisper model names and the configured default."""
    return {
        "models": WHISPER_MODELS,
        "default_model": settings.WHISPER_MODEL,
    }


@app.post("/api/transcribe")
async def transcribe_audio(
    audio: UploadFile = File(..., description="Audio file to transcribe"),
    model: str = Form(default=None, description="Whisper model to use"),
):
    """Receive an audio file, transcribe it with Whisper, return the text."""
    chosen_model = model if model and model in WHISPER_MODELS else settings.WHISPER_MODEL
    logger.info(f"Transcribe request: model={chosen_model}, file={audio.filename}")

    # Save upload to a temp file
    suffix = os.path.splitext(audio.filename or "audio.webm")[1] or ".webm"
    # Whisper requires ffmpeg to decode audio — check early with a clear message
    import shutil
    if not shutil.which("ffmpeg"):
        raise HTTPException(
            status_code=500,
            detail="ffmpeg is not installed or not on PATH. "
                   "Whisper needs ffmpeg to decode audio files. "
                   "Install it: https://ffmpeg.org/download.html  "
                   "(or run: winget install ffmpeg / choco install ffmpeg)",
        )

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    try:
        contents = await audio.read()
        tmp.write(contents)
        tmp.close()

        # Run Whisper in a thread-pool so we don't block the event loop
        import whisper as whisper_lib

        loop = asyncio.get_running_loop()
        start = time.perf_counter()

        def _transcribe():
            mdl = whisper_lib.load_model(chosen_model)
            result = mdl.transcribe(tmp.name, fp16=False)
            return result["text"].strip()

        text = await loop.run_in_executor(None, _transcribe)
        duration_ms = int((time.perf_counter() - start) * 1000)

        logger.info(f"Transcription done ({duration_ms}ms): {text[:80]}...")
        return {"text": text, "model_used": chosen_model, "duration_ms": duration_ms}

    except Exception as exc:
        logger.error(f"Whisper transcription failed: {exc}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {exc}")
    finally:
        # Clean up the temp file
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


# ── Nanobot Agentic Endpoints ───────────────────────────────────────────────


@app.get("/agentic/status")
async def agentic_status():
    """Check if the Nanobot agentic bridge is ready."""
    return nanobot_bridge.get_status()


@app.post("/agentic/search", response_model=AgenticResponse)
async def agentic_search(request: AgenticGoalRequest):
    """Goal-based agentic search — no URL needed."""
    logger.info(f"Agentic search: {request.goal!r}")

    if not nanobot_bridge.is_ready:
        raise HTTPException(
            status_code=503,
            detail=f"Agentic mode unavailable: {nanobot_bridge.error or 'bridge not initialized'}",
        )

    result = await nanobot_bridge.process_goal(
        goal=request.goal,
        context=request.context,
    )

    return AgenticResponse(**result)


@app.post("/agentic/chat", response_model=AgenticResponse)
async def agentic_chat(request: AgenticGoalRequest):
    """Interactive agentic chat — conversational with tool use."""
    logger.info(f"Agentic chat: {request.goal!r}")

    if not nanobot_bridge.is_ready:
        raise HTTPException(
            status_code=503,
            detail=f"Agentic mode unavailable: {nanobot_bridge.error or 'bridge not initialized'}",
        )

    result = await nanobot_bridge.process_goal(
        goal=request.goal,
        context=request.context,
    )

    return AgenticResponse(**result)


# ── Run ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=settings.HOST, port=settings.PORT, reload=True)
