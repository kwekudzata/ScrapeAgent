"""Request history storage backed by a local JSON file."""

from __future__ import annotations

import csv
import io
import json
import logging
import os
from typing import List, Optional

from config import settings
from models import ScrapeResponse

logger = logging.getLogger(__name__)


class HistoryManager:
    """Manages scrape request/response history in a JSON file."""

    def __init__(self, filepath: str | None = None):
        self.filepath = filepath or settings.HISTORY_FILE
        self._ensure_file()

    def _ensure_file(self) -> None:
        if not os.path.exists(self.filepath):
            with open(self.filepath, "w") as f:
                json.dump([], f)

    def _read(self) -> List[dict]:
        try:
            with open(self.filepath, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []

    def _write(self, data: List[dict]) -> None:
        with open(self.filepath, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def add(self, response: ScrapeResponse) -> None:
        """Add a completed scrape to history."""
        data = self._read()
        data.insert(0, response.model_dump(mode="json"))  # Newest first
        # Keep max 500 entries
        if len(data) > 500:
            data = data[:500]
        self._write(data)

    def list_all(self, limit: int = 50, offset: int = 0) -> List[dict]:
        """List history items with pagination."""
        data = self._read()
        return data[offset : offset + limit]

    def get_by_id(self, item_id: str) -> Optional[dict]:
        """Get a single history item by ID."""
        data = self._read()
        for item in data:
            if item.get("id") == item_id:
                return item
        return None

    def delete_by_id(self, item_id: str) -> bool:
        """Delete a single history item by ID. Returns True if deleted."""
        data = self._read()
        filtered_data = [item for item in data if item.get("id") != item_id]
        if len(filtered_data) < len(data):
            self._write(filtered_data)
            return True
        return False

    def clear(self) -> int:
        """Clear all history. Returns number of items cleared."""
        data = self._read()
        count = len(data)
        self._write([])
        return count

    def count(self) -> int:
        return len(self._read())

    def export_json(self) -> str:
        """Export history as JSON string."""
        data = self._read()
        return json.dumps(data, indent=2, ensure_ascii=False)

    def export_csv(self) -> str:
        """Export history as CSV string."""
        data = self._read()
        if not data:
            return ""

        output = io.StringIO()
        writer = csv.writer(output)

        # Header
        writer.writerow(["id", "url", "query", "output_format", "status", "error", "timestamp", "duration_ms"])

        for item in data:
            writer.writerow([
                item.get("id", ""),
                item.get("url", ""),
                item.get("query", ""),
                item.get("output_format", ""),
                item.get("status", ""),
                item.get("error", ""),
                item.get("timestamp", ""),
                item.get("duration_ms", ""),
            ])

        return output.getvalue()


# Module-level singleton
history_manager = HistoryManager()
