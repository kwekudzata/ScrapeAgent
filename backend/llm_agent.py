"""Ollama LLM Agent — async interface to local Ollama models."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

import httpx

from config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Singleton-style connection flag
# ---------------------------------------------------------------------------
_ollama_available: bool | None = None


class OllamaAgent:
    """Async wrapper around the Ollama REST API for scraping intelligence."""

    def __init__(
        self,
        model_name: str | None = None,
        base_url: str | None = None,
        timeout: int | None = None,
    ):
        self.model = model_name or settings.OLLAMA_MODEL
        self.base_url = base_url or settings.OLLAMA_BASE_URL
        self.timeout = timeout or settings.OLLAMA_TIMEOUT
        self.conversation_history: List[Dict[str, str]] = []

    # ------------------------------------------------------------------
    # Connection helpers
    # ------------------------------------------------------------------

    async def test_connection(self) -> Dict[str, Any]:
        """Return connection status + list of available models."""
        global _ollama_available
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                if resp.status_code == 200:
                    models = [m["name"] for m in resp.json().get("models", [])]
                    _ollama_available = True
                    logger.info(f"Ollama connected. Models: {models}")
                    return {
                        "connected": True,
                        "models": models,
                        "active_model": self.model,
                    }
                _ollama_available = False
                return {"connected": False, "error": f"Unexpected status {resp.status_code}"}
        except Exception as exc:
            _ollama_available = False
            logger.warning(f"Ollama offline: {exc}")
            return {"connected": False, "error": str(exc)}

    @staticmethod
    def is_available() -> bool:
        """Quick check — returns cached connection status."""
        return _ollama_available is True

    # ------------------------------------------------------------------
    # Internal: call Ollama generate
    # ------------------------------------------------------------------

    async def _generate(
        self,
        prompt: str,
        *,
        temperature: float = 0.1,
        force_json: bool = True,
    ) -> str:
        """Send a prompt to Ollama and return the raw response text."""
        body: Dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "temperature": temperature,
        }
        if force_json:
            body["format"] = "json"

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.base_url}/api/generate", json=body)
            resp.raise_for_status()
            return resp.json().get("response", "")

    def _truncate(self, text: str, max_chars: int = 4000) -> str:
        if len(text) <= max_chars:
            return text
        return text[:max_chars] + "\n...[content truncated]..."

    def _safe_json(self, raw: str) -> Dict[str, Any]:
        """Try to parse JSON; wrap raw text if it fails."""
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return {"found": True, "data": raw}

    # ------------------------------------------------------------------
    # Public methods
    # ------------------------------------------------------------------

    async def understand_task(self, task: str, scraped_content: str) -> Dict[str, Any]:
        """Use LLM to extract specific information from scraped content."""
        content = self._truncate(scraped_content)
        prompt = f"""You are an AI web scraping assistant. Extract ONLY the information requested.

USER TASK: {task}

WEBSITE CONTENT:
{content}

INSTRUCTIONS:
1. Analyse the user's task carefully.
2. Extract ONLY the information requested.
3. Return the result as a CLEAN JSON object.
4. If information isn't found, return {{"found": false, "message": "information not found"}}
5. DO NOT add explanations — ONLY return JSON.

Example response:
{{"found": true, "data": {{"key1": "value1", "key2": ["item1", "item2"]}}}}

Now extract the information:"""

        try:
            raw = await self._generate(prompt, temperature=0.1)
            return self._safe_json(raw)
        except Exception as exc:
            logger.error(f"understand_task failed: {exc}")
            return {"found": False, "error": str(exc)}

    async def extract_structured_data(self, content: str, schema: Dict) -> Dict:
        """Extract data matching a provided schema."""
        prompt = f"""Extract the following information from the content and return as JSON matching this schema:
{json.dumps(schema, indent=2)}

Content:
{self._truncate(content, 3000)}

Return ONLY valid JSON matching the schema exactly."""

        try:
            raw = await self._generate(prompt, temperature=0.1)
            return self._safe_json(raw)
        except Exception as exc:
            logger.error(f"extract_structured_data failed: {exc}")
            return {"error": str(exc)}

    async def decide_next_step(self, task: str, page_state: Dict) -> Dict:
        """For multi-step scraping: decide what the agent should do next."""
        prompt = f"""Task: {task}
Current page state: {json.dumps(page_state, indent=2)}

What should the agent do next? Choose ONE:
1. CLICK — click on a specific element
2. SCROLL — scroll down for more content
3. EXTRACT — extract data from current page
4. WAIT — wait for dynamic content
5. DONE — task complete

Return ONLY the choice and parameters in JSON:
{{"action": "EXTRACT", "reason": "found the data"}}"""

        try:
            raw = await self._generate(prompt, temperature=0.3)
            return self._safe_json(raw)
        except Exception as exc:
            logger.error(f"decide_next_step failed: {exc}")
            return {"action": "EXTRACT", "error": "fallback"}

    async def summarize_content(self, content: str, max_length: int = 200) -> str:
        """Summarize long content."""
        prompt = f"""Summarize this web content in {max_length} words or less:

{self._truncate(content, 5000)}

Summary:"""

        try:
            return await self._generate(prompt, temperature=0.3, force_json=False)
        except Exception as exc:
            logger.error(f"summarize_content failed: {exc}")
            return content[:max_length]

    async def chat_mode(self, message: str, context: Optional[str] = None) -> str:
        """Interactive chat about scraped data."""
        self.conversation_history.append({"role": "user", "content": message})

        system = f"""You are an AI assistant helping with web scraping.
Context from the website: {context if context else 'No context yet'}

Answer questions about the scraped data helpfully and concisely."""

        messages = [{"role": "system", "content": system}]
        messages.extend(self.conversation_history[-5:])

        prompt = "\n".join([f"{m['role']}: {m['content']}" for m in messages])
        prompt += "\nassistant:"

        try:
            reply = await self._generate(prompt, temperature=0.7, force_json=False)
            self.conversation_history.append({"role": "assistant", "content": reply})
            return reply
        except Exception as exc:
            logger.error(f"chat_mode failed: {exc}")
            return "Sorry, I couldn't process that request."

    async def scrape_with_llm_guidance(
        self, url: str, task: str, fetch_fn, parse_fn, extract_fn
    ) -> Dict[str, Any]:
        """
        Advanced multi-step scraping where the LLM decides each action.

        Parameters
        ----------
        fetch_fn : async callable(url) -> str (HTML)
        parse_fn : callable(html, url) -> BeautifulSoup
        extract_fn : callable(soup, query, url) -> ScrapeResult
        """
        steps_taken = 0
        max_steps = 5
        collected_data: List[Any] = []

        try:
            html = await fetch_fn(url)
            soup = parse_fn(html, url)

            for _ in range(max_steps):
                steps_taken += 1

                # Build page state for the LLM
                text_snippet = soup.get_text(separator="\n", strip=True)[:2000]
                headings = [h.get_text(strip=True) for h in soup.find_all(["h1", "h2", "h3"])[:10]]
                page_state = {
                    "url": url,
                    "text_snippet": text_snippet,
                    "headings": headings,
                    "steps_so_far": steps_taken,
                    "data_collected": len(collected_data),
                }

                decision = await self.decide_next_step(task, page_state)
                action = decision.get("action", "EXTRACT").upper()

                if action == "EXTRACT" or action == "DONE":
                    result = await self.understand_task(task, text_snippet)
                    collected_data.append(result)
                    break
                elif action == "SCROLL":
                    # For now treat scroll as extract (no browser context)
                    result = await self.understand_task(task, text_snippet)
                    collected_data.append(result)
                    break
                else:
                    # CLICK / WAIT — without live browser, fall back to extract
                    result = await self.understand_task(task, text_snippet)
                    collected_data.append(result)
                    break

            summary = await self.summarize_content(text_snippet, 100)

            return {
                "url": url,
                "task": task,
                "steps_taken": steps_taken,
                "data": collected_data,
                "summary": summary,
                "model_used": self.model,
                "status": "success",
            }
        except Exception as exc:
            logger.exception(f"scrape_with_llm_guidance failed for {url}")
            return {
                "url": url,
                "task": task,
                "steps_taken": steps_taken,
                "data": collected_data,
                "summary": None,
                "model_used": self.model,
                "status": "error",
                "error": str(exc),
            }