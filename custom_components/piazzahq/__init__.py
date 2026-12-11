"""The Piazza HQ integration.

Reuses the exact same underlying actions the REST (rest_command) and MQTT
doors already call in piazzahq/server.js -- turning a screen's TV/monitor on
or off, and applying a saved layout (which also switches light/dark theme)
to a display. This integration adds a third door: a native config flow and
real entities instead of hand-written YAML or a broker, discovering valid
screens/displays/saved-layouts on its own via the automation-token's
read-only endpoints.

It also goes the other way: Piazza HQ's status (is each screen online, what
version, which display), its agenda (next event, events today, reminders) and
a calendar entity are readable from Home Assistant, and two services put a
message on the wall (or take it down) so an automation can talk to the house.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import PiazzaHQApiClient, PiazzaHQConnectionError, PiazzaHQAuthError, PiazzaHQError
from .const import CONF_TOKEN, DOMAIN, UPDATE_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

SERVICE_NOTIFY = "notify"
SERVICE_CLEAR_NOTIFICATION = "clear_notification"
SERVICE_SHOW = "show"

NOTIFY_SCHEMA = vol.Schema(
    {
        vol.Required("message"): cv.string,
        vol.Optional("title"): cv.string,
        vol.Optional("tag"): cv.string,
        vol.Optional("seconds"): vol.All(vol.Coerce(int), vol.Range(min=0, max=86400)),
        vol.Optional("phone", default=False): cv.boolean,
    }
)
CLEAR_SCHEMA = vol.Schema({vol.Required("tag"): cv.string})
SHOW_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Exclusive("camera", "what"): cv.string,
            vol.Exclusive("photo", "what"): cv.string,
            vol.Optional("seconds"): vol.All(vol.Coerce(int), vol.Range(min=5, max=600)),
            vol.Optional("title"): cv.string,
            vol.Optional("screen"): cv.string,
        }
    ),
    cv.has_at_least_one_key("camera", "photo"),
)


@dataclass
class PiazzaHQData:
    """What the coordinator fetches each cycle."""

    screens: list[dict] = field(default_factory=list)       # screens with TV control (the power switches)
    displays: list[dict] = field(default_factory=list)
    saved_layouts: list[dict] = field(default_factory=list)
    status: dict = field(default_factory=dict)               # host + every screen: online, version, display
    agenda: dict = field(default_factory=dict)               # now / next / today / reminders


class PiazzaHQCoordinator(DataUpdateCoordinator[PiazzaHQData]):
    """Periodically re-reads screens, displays, saved layouts, status and the agenda.

    There is no push/webhook path back from Piazza HQ, so this polls. The
    layout selector stays optimistic (see the select entity's own docstring),
    while online, version and the agenda are real readings from the last poll.
    A screen or saved layout added in Piazza HQ *after* setup shows up as a
    new entity without the household needing to reload the integration.
    """

    def __init__(self, hass: HomeAssistant, client: PiazzaHQApiClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=UPDATE_INTERVAL_SECONDS),
        )
        self.client = client

    async def _async_update_data(self) -> PiazzaHQData:
        try:
            screens = await self.client.async_get_screens()
            displays = await self.client.async_get_displays()
            saved_layouts = await self.client.async_get_saved_layouts()
        except PiazzaHQAuthError as err:
            # A token revoked/regenerated from inside Piazza HQ after setup --
            # surfaces as the entry needing reauth rather than entities just
            # silently going unavailable with no indication why.
            raise UpdateFailed("Automation token no longer valid") from err
        except PiazzaHQConnectionError as err:
            raise UpdateFailed(str(err)) from err
        # Status and agenda are newer than the lists above: a Piazza HQ that has
        # not been updated yet answers 404. That must not take the switches and
        # selects down, so those two fall back to empty and their entities show
        # as unavailable until the device is updated.
        try:
            status = await self.client.async_get_status()
        except PiazzaHQError:
            status = {}
        try:
            agenda = await self.client.async_get_agenda()
        except PiazzaHQError:
            agenda = {}
        return PiazzaHQData(
            screens=screens, displays=displays, saved_layouts=saved_layouts, status=status or {}, agenda=agenda or {}
        )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    session = async_get_clientsession(hass)
    client = PiazzaHQApiClient(session, entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_TOKEN])

    coordinator = PiazzaHQCoordinator(hass, client)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_NOTIFY)
            hass.services.async_remove(DOMAIN, SERVICE_SHOW)
            hass.services.async_remove(DOMAIN, SERVICE_CLEAR_NOTIFICATION)
    return unload_ok


def _coordinators(hass: HomeAssistant) -> list[PiazzaHQCoordinator]:
    return [c for c in hass.data.get(DOMAIN, {}).values() if isinstance(c, PiazzaHQCoordinator)]


def _register_services(hass: HomeAssistant) -> None:
    """notify / clear_notification: sent to every connected Piazza HQ (almost always one)."""
    if hass.services.has_service(DOMAIN, SERVICE_NOTIFY):
        return

    async def _notify(call: ServiceCall) -> None:
        data = call.data
        errors: list[str] = []
        for coordinator in _coordinators(call.hass):
            try:
                await coordinator.client.async_notify(
                    data["message"],
                    title=data.get("title"),
                    tag=data.get("tag"),
                    seconds=data.get("seconds"),
                    phone=data.get("phone", False),
                )
            except PiazzaHQError as err:
                errors.append(str(err))
        if errors:
            raise HomeAssistantError("; ".join(errors))

    async def _clear(call: ServiceCall) -> None:
        errors: list[str] = []
        for coordinator in _coordinators(call.hass):
            try:
                await coordinator.client.async_notify_clear(call.data["tag"])
            except PiazzaHQError as err:
                errors.append(str(err))
        if errors:
            raise HomeAssistantError("; ".join(errors))

    async def _show(call: ServiceCall) -> None:
        data = call.data
        errors: list[str] = []
        for coordinator in _coordinators(call.hass):
            try:
                await coordinator.client.async_show(
                    camera=data.get("camera"),
                    photo=data.get("photo"),
                    seconds=data.get("seconds"),
                    title=data.get("title"),
                    screen=data.get("screen"),
                )
            except PiazzaHQError as err:
                errors.append(str(err))
        if errors:
            raise HomeAssistantError("; ".join(errors))

    hass.services.async_register(DOMAIN, SERVICE_NOTIFY, _notify, schema=NOTIFY_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SHOW, _show, schema=SHOW_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_CLEAR_NOTIFICATION, _clear, schema=CLEAR_SCHEMA)
