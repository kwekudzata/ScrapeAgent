"""Core web scraping engine using BeautifulSoup, httpx, and optional Playwright for JS rendering."""

from __future__ import annotations

import re
import time
import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from config import settings
from models import OutputFormat, ScrapeRequest, ScrapeResult

logger = logging.getLogger(__name__)


async def fetch_page(
    url: str,
    custom_headers: Optional[Dict[str, str]] = None,
) -> httpx.Response:
    """Fetch a web page asynchronously with timeout and retries."""

    headers = {
        "User-Agent": settings.USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }
    if custom_headers:
        headers.update(custom_headers)

    async with httpx.AsyncClient(
        timeout=settings.REQUEST_TIMEOUT,
        follow_redirects=True,
        verify=False,  # Allow self-signed certs
    ) as client:
        for attempt in range(3):
            try:
                response = await client.get(url, headers=headers)
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError:
                raise
            except (httpx.ConnectError, httpx.ReadTimeout) as exc:
                if attempt == 2:
                    raise
                logger.warning(f"Retry {attempt + 1}/3 for {url}: {exc}")
                await _async_sleep(1 * (attempt + 1))

    raise RuntimeError("Unreachable")


async def _async_sleep(seconds: float) -> None:
    import asyncio
    await asyncio.sleep(seconds)


def _sync_fetch_page_with_js(url: str, timeout: int, user_agent: str) -> str:
    from playwright.sync_api import sync_playwright
    
    logger.info(f"Using Playwright (headless browser) for: {url}")
    with sync_playwright() as pw:
        # Pass basic arguments to make the headless browser look more like a real user
        browser = pw.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"]
        )
        try:
            context = browser.new_context(
                user_agent=user_agent,
                viewport={"width": 1280, "height": 720},
            )
            
            # Add an init script to overwrite the webdriver property to evade basic bot detection
            context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            )
            
            page = context.new_page()
            
            # Go to the URL and wait for the base DOM to load
            page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=timeout,
            )
            
            # Explicitly wait for the network to idle (API requests etc.)
            try:
                page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                # If networkidle times out, it's often due to long-polling or analytics.
                # Just catch the exception and proceed.
                logger.warning(f"Timeout waiting for networkidle on {url}")
                pass
                
            # Extra manual timeout to allow React/Vue to finish its "painting" phase
            page.wait_for_timeout(3000)
            
            return page.content()
        finally:
            browser.close()

async def fetch_page_with_js(url: str) -> str:
    """Fetch a page using a headless browser to render JavaScript (for SPAs)."""
    from fastapi.concurrency import run_in_threadpool
    
    # Run Playwright in a separate thread to avoid event loop conflicts with Uvicorn on Windows
    return await run_in_threadpool(
        _sync_fetch_page_with_js, 
        url, 
        settings.PLAYWRIGHT_TIMEOUT,
        settings.USER_AGENT
    )


def parse_page(html: str, base_url: str) -> BeautifulSoup:
    """Parse HTML content with BeautifulSoup."""
    return BeautifulSoup(html, "lxml")


def extract_data(soup: BeautifulSoup, query: str, base_url: str) -> ScrapeResult:
    """Extract structured data from parsed HTML based on the user's query."""

    result = ScrapeResult()

    # --- Title ---
    title_tag = soup.find("title")
    result.title = title_tag.get_text(strip=True) if title_tag else None

    # --- Meta description ---
    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        result.meta_description = meta["content"]

    # --- Headings ---
    for tag in soup.find_all(re.compile(r"^h[1-6]$")):
        text = tag.get_text(strip=True)
        if text:
            result.all_headings.append(text)

    # --- Links ---
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True)
        absolute = urljoin(base_url, href)
        result.all_links.append({"text": text or "(no text)", "url": absolute})

    # --- Full visible text ---
    for tag in soup(["script", "style", "noscript", "svg", "path"]):
        tag.decompose()

    full_text = soup.get_text(separator="\n", strip=True)
    result.word_count = len(full_text.split())
    result.raw_text_snippet = full_text[:2000]

    # --- Query-matched content ---
    query_lower = query.lower()
    keywords = [k.strip() for k in query_lower.split() if len(k.strip()) > 2]

    # Search paragraphs, list items, divs, table cells
    searchable_tags = soup.find_all(["p", "li", "td", "th", "span", "div", "article", "section"])
    seen = set()
    for tag in searchable_tags:
        text = tag.get_text(strip=True)
        if not text or len(text) < 10 or text in seen:
            continue
        text_lower = text.lower()
        # Match if any keyword is found
        if any(kw in text_lower for kw in keywords):
            seen.add(text)
            result.matched_content.append(text)

    # Deduplicate: remove entries that are substrings of longer entries
    result.matched_content = _deduplicate(result.matched_content)

    return result


def _deduplicate(items: List[str]) -> List[str]:
    """Remove items that are substrings of other items."""
    if not items:
        return items
    sorted_items = sorted(items, key=len, reverse=True)
    deduped: List[str] = []
    for item in sorted_items:
        if not any(item in existing for existing in deduped):
            deduped.append(item)
    return deduped[:50]  # Cap at 50 results


def format_result(
    result: ScrapeResult, output_format: OutputFormat, query: str, url: str
) -> str:
    """Format the scrape result into the requested output format."""

    if output_format == OutputFormat.JSON:
        import json
        return json.dumps(result.model_dump(), indent=2, ensure_ascii=False)

    elif output_format == OutputFormat.MARKDOWN:
        lines = [
            f"# Scrape Results for: {url}",
            f"**Query:** {query}",
            "",
            f"## Page Title",
            f"{result.title or 'N/A'}",
            "",
            f"## Meta Description",
            f"{result.meta_description or 'N/A'}",
            "",
            f"## Matched Content ({len(result.matched_content)} results)",
        ]
        for i, item in enumerate(result.matched_content, 1):
            lines.append(f"{i}. {item}")
        lines.append("")
        lines.append(f"## Headings ({len(result.all_headings)})")
        for h in result.all_headings:
            lines.append(f"- {h}")
        lines.append("")
        lines.append(f"## Links ({len(result.all_links)})")
        for link in result.all_links[:20]:
            lines.append(f"- [{link['text']}]({link['url']})")
        lines.append("")
        lines.append(f"**Word count:** {result.word_count}")
        return "\n".join(lines)

    else:  # TEXT
        lines = [
            f"=== Scrape Results ===",
            f"URL: {url}",
            f"Query: {query}",
            f"Title: {result.title or 'N/A'}",
            f"Description: {result.meta_description or 'N/A'}",
            f"Word Count: {result.word_count}",
            "",
            "--- Matched Content ---",
        ]
        for i, item in enumerate(result.matched_content, 1):
            lines.append(f"  {i}. {item}")
        lines.append("")
        lines.append("--- Headings ---")
        for h in result.all_headings:
            lines.append(f"  - {h}")
        return "\n".join(lines)


async def scrape(request: ScrapeRequest) -> dict:
    """Main scraping pipeline: fetch → parse → extract → format."""

    start = time.perf_counter()

    try:
        if request.render_js:
            html = await fetch_page_with_js(request.url)
        else:
            response = await fetch_page(request.url, request.custom_headers)
            html = response.text
        soup = parse_page(html, str(request.url))
        result = extract_data(soup, request.query, str(request.url))
        formatted = format_result(result, request.output_format, request.query, str(request.url))

        duration = int((time.perf_counter() - start) * 1000)

        return {
            "result": result.model_dump(),
            "formatted_result": formatted,
            "status": "success",
            "error": None,
            "duration_ms": duration,
        }

    except httpx.HTTPStatusError as exc:
        duration = int((time.perf_counter() - start) * 1000)
        return {
            "result": None,
            "formatted_result": None,
            "status": "error",
            "error": f"HTTP {exc.response.status_code}: {exc.response.reason_phrase}",
            "duration_ms": duration,
        }

    except httpx.ConnectError:
        duration = int((time.perf_counter() - start) * 1000)
        return {
            "result": None,
            "formatted_result": None,
            "status": "error",
            "error": f"Connection failed: Could not reach {request.url}",
            "duration_ms": duration,
        }

    except httpx.ReadTimeout:
        duration = int((time.perf_counter() - start) * 1000)
        return {
            "result": None,
            "formatted_result": None,
            "status": "error",
            "error": f"Timeout: Server did not respond within {settings.REQUEST_TIMEOUT}s",
            "duration_ms": duration,
        }

    except Exception as exc:
        duration = int((time.perf_counter() - start) * 1000)
        logger.exception(f"Unexpected error scraping {request.url}")
        return {
            "result": None,
            "formatted_result": None,
            "status": "error",
            "error": f"Unexpected error: {str(exc)}",
            "duration_ms": duration,
        }


async def scrape_intelligent(url: str, query: str, render_js: bool = False, output_format_str: str = "json") -> dict:
    """Scrape a URL and enhance extraction with LLM understanding.

    Falls back to rule-based extraction if Ollama is unavailable.
    """
    from llm_agent import OllamaAgent
    from models import OutputFormat

    start = time.perf_counter()
    llm_used = False
    model_name = None

    try:
        # --- Standard fetch & parse ---
        if render_js:
            html = await fetch_page_with_js(url)
        else:
            response = await fetch_page(url)
            html = response.text

        soup = parse_page(html, url)
        rule_result = extract_data(soup, query, url)

        # Get raw text for LLM
        raw_text = rule_result.raw_text_snippet or ""

        # --- LLM Enhancement ---
        llm_data = None
        agent = OllamaAgent()

        if agent.is_available():
            try:
                llm_data = await agent.understand_task(query, raw_text)
                llm_used = True
                model_name = agent.model
            except Exception as exc:
                logger.warning(f"LLM extraction failed, using rule-based: {exc}")
        else:
            logger.info("Ollama not available, using rule-based extraction only")

        # --- Format output ---
        fmt = OutputFormat(output_format_str)
        formatted = format_result(rule_result, fmt, query, url)

        duration = int((time.perf_counter() - start) * 1000)

        return {
            "result": rule_result.model_dump(),
            "formatted_result": formatted,
            "llm_result": llm_data,
            "llm_used": llm_used,
            "model_used": model_name,
            "status": "success",
            "error": None,
            "duration_ms": duration,
        }

    except Exception as exc:
        duration = int((time.perf_counter() - start) * 1000)
        logger.exception(f"Intelligent scrape failed for {url}")
        return {
            "result": None,
            "formatted_result": None,
            "llm_result": None,
            "llm_used": False,
            "model_used": None,
            "status": "error",
            "error": str(exc),
            "duration_ms": duration,
        }
