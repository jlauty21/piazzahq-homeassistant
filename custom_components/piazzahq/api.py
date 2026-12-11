"""Thin async client for Piazza HQ's automation-token REST surface.

Wraps the endpoints already documented for the REST/rest_command door
(POST .../tv/:action, POST saved-layouts/:id/apply), the read-only discovery
endpoints (GET .../screens, .../displays, .../saved-layouts), and the ones
added for status, agenda, events, wall messages and a display reload — see
piazzahq/server.js's AUTOMATION_CONTROL_ROUTES and src/automation-api.js.
No logic lives here beyond HTTP plumbing.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = 10


class PiazzaHQError(Exception):
    """Base error for anything that goes wrong talking to Piazza HQ."""


class PiazzaHQConnectionError(PiazzaHQError):
    """Couldn't reach the host at all (wrong IP/port, device offline)."""


class PiazzaHQAuthError(PiazzaHQError):
    """Reached the host, but the automation token was rejected."""


class PiazzaHQApiClient:
    """Talks to one Piazza HQ device over its automation-token REST door."""

    def __init__(self, session: aiohttp.ClientSession, host: str, port: int, token: str) -> None:
        self._session = session
        self._base_url = f"http://{host}:{port}"
        self._token = token

    async def _request(self, method: str, path: str, json: dict[str, Any] | None = None) -> Any:
        url = f"{self._base_url}{path}"
        headers = {"Authorization": f"Bearer {self._token}"}
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                async with self._session.request(method, url, headers=headers, json=json) as resp:
                    if resp.status == 401:
                        raise PiazzaHQAuthError(f"Automation token rejected by {self._base_url}")
                    resp.raise_for_status()
                    if resp.content_type == "application/json":
                        return await resp.json()
                    return None
        except PiazzaHQAuthError:
            raise
        except (asyncio.TimeoutError, aiohttp.ClientConnectionError) as err:
            raise PiazzaHQConnectionError(f"Could not reach {self._base_url}: {err}") from err
        except aiohttp.ClientResponseError as err:
            raise PiazzaHQConnectionError(f"{self._base_url} returned HTTP {err.status}") from err

    async def async_get_screens(self) -> list[dict[str, str]]:
        """Screens with TV control configured — [{device_id, name}]."""
        return await self._request("GET", "/api/automation/screens")

    async def async_get_displays(self) -> list[dict[str, str]]:
        """Displays — [{slug, name}]."""
        return await self._request("GET", "/api/automation/displays")

    async def async_get_saved_layouts(self) -> list[dict[str, Any]]:
        """Saved layouts — [{id, name}]."""
        return await self._request("GET", "/api/automation/saved-layouts")

    async def async_tv_action(self, device_id: str, action: str) -> None:
        """action is 'power-on' or 'power-off'."""
        await self._request("POST", f"/api/screens/{device_id}/tv/{action}")

    async def async_apply_layout(self, layout_id: int, display_slug: str) -> None:
        await self._request(
            "POST", f"/api/saved-layouts/{layout_id}/apply", json={"mode": "current", "display": display_slug}
        )

    async def async_get_status(self) -> dict[str, Any]:
        """The device and its screens -- {host, screens: [...], displays: [...]}."""
        return await self._request("GET", "/api/automation/status")

    async def async_get_agenda(self) -> dict[str, Any]:
        """Event on now, next event, today's events, reminders scheduled today."""
        return await self._request("GET", "/api/automation/agenda")

    async def async_get_events(self, start: str, end: str) -> list[dict[str, Any]]:
        """Events between two YYYY-MM-DD dates (inclusive), as the wall shows them."""
        return await self._request("GET", f"/api/automation/events?from={start}&to={end}")

    async def async_notify(
        self,
        message: str,
        title: str | None = None,
        tag: str | None = None,
        seconds: int | None = None,
        phone: bool = False,
    ) -> None:
        """Put a message on the wall (and on phones when phone=True)."""
        body: dict[str, Any] = {"message": message, "phone": phone}
        if title:
            body["title"] = title
        if tag:
            body["tag"] = tag
        if seconds is not None:
            body["seconds"] = seconds
        await self._request("POST", "/api/automation/notify", json=body)

    async def async_show(
        self,
        camera: str | None = None,
        photo: str | None = None,
        seconds: int | None = None,
        title: str | None = None,
        screen: str | None = None,
    ) -> None:
        """Pop a camera or a photo up on the wall for a while."""
        body: dict[str, Any] = {}
        if camera:
            body["camera"] = camera
        if photo:
            body["photo"] = photo
        if seconds is not None:
            body["seconds"] = seconds
        if title:
            body["title"] = title
        if screen:
            body["screen"] = screen
        await self._request("POST", "/api/automation/show", json=body)

    async def async_notify_clear(self, tag: str) -> None:
        """Take a tagged wall message down."""
        await self._request("POST", "/api/automation/notify/clear", json={"tag": tag})

    async def async_reload_display(self, device_id: str) -> None:
        """Reload a screen's display page."""
        await self._request("POST", f"/api/screens/{device_id}/reload-display", json={})

    async def async_validate(self) -> None:
        """Cheapest real call that proves both connectivity and a valid token.

        Used by the config flow — raises PiazzaHQConnectionError or
        PiazzaHQAuthError on failure, returns nothing on success.
        """
        await self.async_get_screens()
