"""Nanobot AgentLoop bridge — integrates Nanobot's agentic orchestration into ScrapeAgent.

All Nanobot imports are deferred to initialize() so the server can start
even if the Nanobot source or its dependencies are unavailable.
"""

from __future__ import annotations

import asyncio
import logging
import re
import sys
import time
from pathlib import Path
from typing import Any

from config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Nanobot package discovery — add the Nanobot repo to sys.path so imports work
# without requiring a pip install.
# ---------------------------------------------------------------------------
_NANOBOT_ROOT = Path(settings.NANOBOT_ROOT) if settings.NANOBOT_ROOT else None


# ── The Bridge ──────────────────────────────────────────────────────────────


class NanobotBridge:
    """Wraps Nanobot's AgentLoop for use inside the ScrapeAgent FastAPI backend."""

    def __init__(self) -> None:
        self._agent = None  # AgentLoop (set by initialize)
        self._ready = False
        self._error: str | None = None

    @property
    def is_ready(self) -> bool:
        return self._ready

    @property
    def error(self) -> str | None:
        return self._error

    async def initialize(self) -> None:
        """Create the AgentLoop with LiteLLM -> Ollama provider + custom tools.

        All heavy imports happen here so the server can still boot if
        Nanobot or its transitive dependencies are missing.
        """
        try:
            # --- Lazy imports (Nanobot + deps) ---
            if _NANOBOT_ROOT is None:
                raise RuntimeError(
                    "NANOBOT_ROOT not configured. Set the NANOBOT_ROOT environment variable "
                    "to the path of your Nanobot installation."
                )
            nanobot_path = str(_NANOBOT_ROOT)
            if nanobot_path not in sys.path:
                sys.path.insert(0, nanobot_path)

            from nanobot.agent.loop import AgentLoop
            from nanobot.agent.tools.base import Tool
            from nanobot.bus.queue import MessageBus
            from nanobot.providers.litellm_provider import LiteLLMProvider

            # --- Build custom tool classes on the fly ---
            # (They must subclass Tool which is only available after import)

            class PlaywrightScrapeTool(Tool):
                name = "playwright_scrape"
                description = (
                    "Scrape a web page by URL using a headless browser (Playwright). "
                    "Renders JavaScript fully, then returns the page title, headings, "
                    "links, and raw text. Use this for pages that require JS rendering."
                )
                parameters = {
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "description": "URL to scrape"},
                        "query": {"type": "string", "description": "What information to extract from the page"},
                    },
                    "required": ["url", "query"],
                }

                async def execute(self, url: str, query: str, **kwargs: Any) -> str:
                    from scraper import fetch_page_with_js, parse_page, extract_data, format_result
                    from models import OutputFormat
                    try:
                        html = await fetch_page_with_js(url)
                        soup = parse_page(html, url)
                        result = extract_data(soup, query, url)
                        formatted = format_result(result, OutputFormat.TEXT, query, url)
                        return formatted[:5000]
                    except Exception as exc:
                        return f"Error scraping {url}: {exc}"

            class ExtractDataTool(Tool):
                name = "extract_data"
                description = (
                    "Fetch a web page (fast, no JS rendering) and extract structured data "
                    "matching a query. Returns matched content, headings, links, and text snippets."
                )
                parameters = {
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "description": "URL to fetch and extract from"},
                        "query": {"type": "string", "description": "What information to extract"},
                    },
                    "required": ["url", "query"],
                }

                async def execute(self, url: str, query: str, **kwargs: Any) -> str:
                    from scraper import fetch_page, parse_page, extract_data, format_result
                    from models import OutputFormat
                    try:
                        response = await fetch_page(url)
                        soup = parse_page(response.text, url)
                        result = extract_data(soup, query, url)
                        formatted = format_result(result, OutputFormat.TEXT, query, url)
                        return formatted[:5000]
                    except Exception as exc:
                        return f"Error extracting from {url}: {exc}"

            class OllamaAnalyzeTool(Tool):
                name = "ollama_analyze"
                description = (
                    "Send scraped web content to the local Ollama LLM for intelligent analysis. "
                    "Use this to extract specific data points, summarize, or answer questions "
                    "about content you already have."
                )
                parameters = {
                    "type": "object",
                    "properties": {
                        "task": {"type": "string", "description": "What to extract or analyze"},
                        "content": {"type": "string", "description": "The scraped web content to analyze"},
                    },
                    "required": ["task", "content"],
                }

                async def execute(self, task: str, content: str, **kwargs: Any) -> str:
                    from llm_agent import OllamaAgent
                    import json
                    agent = OllamaAgent()
                    if not agent.is_available():
                        return "Error: Ollama is not available. Cannot analyze content with LLM."
                    try:
                        result = await agent.understand_task(task, content)
                        return json.dumps(result, indent=2, ensure_ascii=False)
                    except Exception as exc:
                        return f"Error analyzing content: {exc}"

            class TavilySearchTool(Tool):
                name = "tavily_search"
                description = (
                    "Search the web using Tavily Search API. Useful for finding up-to-date "
                    "information, news, and gathering source URLs before scraping."
                )
                parameters = {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query"},
                    },
                    "required": ["query"],
                }

                async def execute(self, query: str, **kwargs: Any) -> str:
                    api_key = settings.TAVILY_API_KEY
                    if not api_key:
                        return "Error: TAVILY_API_KEY is not configured in .env"
                        
                    import httpx
                    import json
                    
                    try:
                        async with httpx.AsyncClient(timeout=10.0) as client:
                            resp = await client.post(
                                "https://api.tavily.com/search",
                                json={
                                    "api_key": api_key,
                                    "query": query,
                                    "search_depth": "basic",
                                    "include_answer": False,
                                    "include_raw_content": False,
                                    "max_results": 5,
                                },
                            )
                            resp.raise_for_status()
                            data = resp.json()
                            
                            results = data.get("results", [])
                            if not results:
                                return "No results found."
                                
                            lines = [f"Search results for: {query}\n"]
                            for r in results:
                                title = r.get("title", "No title")
                                url = r.get("url", "No URL")
                                content = r.get("content", "")
                                lines.append(f"Title: {title}\nURL: {url}\nSnippet: {content}\n")
                                
                            return "\n---\n".join(lines)
                    except Exception as exc:
                        return f"Tavily search error: {exc}"

            # --- Assemble the AgentLoop ---
            workspace = Path(settings.NANOBOT_WORKSPACE).resolve()
            workspace.mkdir(parents=True, exist_ok=True)

            # Load Nanobot's native configuration (~/.nanobot/config.json)
            # so the agentic mode uses the LLM paired with Nanobot, while
            # normal/AI mode uses Ollama.
            from nanobot.config.loader import load_config
            nano_config = load_config()

            model_id = nano_config.agents.defaults.model
            p_cfg = nano_config.get_provider(model_id)
            p_name = nano_config.get_provider_name(model_id)

            provider = LiteLLMProvider(
                api_key=p_cfg.api_key if p_cfg else None,
                api_base=nano_config.get_api_base(model_id),
                default_model=model_id,
                extra_headers=p_cfg.extra_headers if p_cfg else None,
                provider_name=p_name,
            )

            bus = MessageBus()

            self._agent = AgentLoop(
                bus=bus,
                provider=provider,
                workspace=workspace,
                model=model_id,
                max_iterations=settings.NANOBOT_MAX_ITERATIONS,
                temperature=0.1,
            )

            # Register custom ScrapeAgent tools alongside the defaults
            self._agent.tools.register(PlaywrightScrapeTool())
            self._agent.tools.register(ExtractDataTool())
            self._agent.tools.register(OllamaAnalyzeTool())
            self._agent.tools.register(TavilySearchTool())

            # Remove tools that don't make sense in an API context (and brave_search)
            for unwanted in ("exec", "write_file", "edit_file", "spawn", "cron", "message", "brave_search"):
                self._agent.tools.unregister(unwanted)

            self._ready = True
            logger.info(
                "NanobotBridge initialized — model: %s, workspace: %s, tools: %s",
                self._agent.model,
                workspace,
                self._agent.tools.tool_names,
            )
        except Exception as exc:
            self._error = str(exc)
            self._ready = False
            logger.error("NanobotBridge init failed: %s", exc, exc_info=True)

    async def process_goal(self, goal: str, context: str | None = None) -> dict:
        """
        Process a natural language goal through the agent loop.

        Returns a dict with: answer, steps, sources, duration_ms, model_used.
        """
        if not self._ready or self._agent is None:
            return {
                "answer": "Agentic mode is not available. The bridge failed to initialize.",
                "steps": [],
                "sources": [],
                "duration_ms": 0,
                "model_used": None,
            }

        start = time.perf_counter()
        steps: list[str] = []

        async def _on_progress(content: str, *, tool_hint: bool = False) -> None:
            if tool_hint:
                steps.append(f"🔧 {content}")
            else:
                steps.append(content)

        # Build a richer prompt for the agent
        enhanced_goal = self._build_prompt(goal, context)

        try:
            answer = await self._agent.process_direct(
                content=enhanced_goal,
                session_key="scrapeagent:agentic",
                on_progress=_on_progress,
            )
        except Exception as exc:
            logger.exception("AgentLoop.process_direct failed")
            answer = f"Sorry, the agent encountered an error: {exc}"

        duration_ms = int((time.perf_counter() - start) * 1000)

        # Extract URLs from steps for the sources list
        sources = self._extract_urls(steps)

        return {
            "answer": answer,
            "steps": steps,
            "sources": sources,
            "duration_ms": duration_ms,
            "model_used": self._agent.model if self._agent else None,
        }

    def get_status(self) -> dict:
        """Return bridge readiness info."""
        return {
            "ready": self._ready,
            "error": self._error,
            "model": self._agent.model if self._agent else None,
            "tools": self._agent.tools.tool_names if self._agent else [],
            "tavily_search": bool(settings.TAVILY_API_KEY),
            "workspace": str(Path(settings.NANOBOT_WORKSPACE).resolve()),
        }

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _build_prompt(goal: str, context: str | None) -> str:
        parts = [
            "You are an intelligent web research agent. You have access to tools "
            "for searching the web, fetching pages, and scraping structured data.",
            "",
            "Available custom tools:",
            "- **extract_data**: Fast fetch + structured extraction (no JS rendering)",
            "- **playwright_scrape**: Full JS-rendered scrape via headless browser",
            "- **ollama_analyze**: Send content to the local LLM for analysis",
            "- **tavily_search**: Search the web using Tavily Search API",
            "- **web_fetch**: Fetch and read a URL's content",
            "",
            "STRATEGY:",
            "1. If the user gives a URL, use extract_data or playwright_scrape.",
            "2. If no URL is given, use tavily_search to find relevant pages first.",
            "3. After scraping, use the data directly — do NOT call ollama_analyze unless the user specifically requests AI analysis.",
            "4. Always provide a clear, structured final answer.",
            "",
            f"USER GOAL: {goal}",
        ]
        if context:
            parts.append(f"\nADDITIONAL CONTEXT: {context}")
        return "\n".join(parts)

    @staticmethod
    def _extract_urls(steps: list[str]) -> list[str]:
        """Pull unique URLs out of the step log."""
        url_pattern = re.compile(r'https?://[^\s"\')]+')
        seen: set[str] = set()
        urls: list[str] = []
        for step in steps:
            for match in url_pattern.findall(step):
                clean = match.rstrip(".,;:\"')")
                if clean not in seen:
                    seen.add(clean)
                    urls.append(clean)
        return urls
