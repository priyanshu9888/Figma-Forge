"""
FigmaForge - Figma API Client
Handles all communication with the Figma REST API.
"""

import os
import time
import requests
from typing import Optional


class FigmaAPIError(Exception):
    """Raised when the Figma API returns an error."""
    pass


class FigmaClient:
    """
    Client for the Figma REST API.

    Usage:
        client = FigmaClient(token="your_figma_token")
        file_data = client.get_file("abc123filekey")
    """

    BASE_URL = "https://api.figma.com/v1"

    def __init__(self, token: Optional[str] = None, max_retries: int = 3, retry_delay: float = 1.0):
        self.token = token or os.getenv("FIGMA_TOKEN")
        if not self.token:
            raise FigmaAPIError("FIGMA_TOKEN is not set. Provide it as argument or environment variable.")
        self.session = requests.Session()
        self.session.headers.update({
            "X-Figma-Token": self.token,
            "Content-Type": "application/json",
        })
        self.max_retries = max_retries
        self.retry_delay = retry_delay

    def _request(self, method: str, path: str, **kwargs) -> dict:
        """Make an HTTP request with retry logic."""
        url = f"{self.BASE_URL}{path}"
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.request(method, url, timeout=30, **kwargs)
                if resp.status_code == 200:
                    return resp.json()
                elif resp.status_code == 403:
                    raise FigmaAPIError("Unauthorized. Check your FIGMA_TOKEN and file access.")
                elif resp.status_code == 404:
                    raise FigmaAPIError(f"Figma resource not found: {path}")
                elif resp.status_code == 429:
                    wait = int(resp.headers.get("Retry-After", self.retry_delay * attempt))
                    time.sleep(wait)
                    continue
                else:
                    raise FigmaAPIError(f"Figma API error {resp.status_code}: {resp.text}")
            except requests.exceptions.ConnectionError as e:
                if attempt == self.max_retries:
                    raise FigmaAPIError(f"Connection failed after {self.max_retries} retries: {e}")
                time.sleep(self.retry_delay * attempt)
        raise FigmaAPIError("Max retries exceeded")

    def get_file(self, file_key: str) -> dict:
        """
        Fetch the full Figma file data.
        GET /v1/files/{file_key}
        """
        return self._request("GET", f"/files/{file_key}")

    def get_file_nodes(self, file_key: str, node_ids: list[str]) -> dict:
        """
        Fetch specific nodes from a Figma file.
        GET /v1/files/{file_key}/nodes?ids=...
        """
        ids = ",".join(node_ids)
        return self._request("GET", f"/files/{file_key}/nodes", params={"ids": ids})

    def get_images(self, file_key: str, node_ids: list[str], fmt: str = "png", scale: float = 2.0) -> dict:
        """
        Export images for specified nodes.
        GET /v1/images/{file_key}?ids=...&format=png&scale=2
        """
        ids = ",".join(node_ids)
        return self._request(
            "GET",
            f"/images/{file_key}",
            params={"ids": ids, "format": fmt, "scale": scale},
        )

    def get_file_styles(self, file_key: str) -> dict:
        """
        Fetch styles defined in the Figma file.
        GET /v1/files/{file_key}/styles
        """
        return self._request("GET", f"/files/{file_key}/styles")

    def get_file_components(self, file_key: str) -> dict:
        """
        Fetch components defined in the Figma file.
        GET /v1/files/{file_key}/components
        """
        return self._request("GET", f"/files/{file_key}/components")

    def get_team_projects(self, team_id: str) -> dict:
        """Get all projects for a Figma team."""
        return self._request("GET", f"/teams/{team_id}/projects")

    def get_project_files(self, project_id: str) -> dict:
        """Get all files in a Figma project."""
        return self._request("GET", f"/projects/{project_id}/files")
