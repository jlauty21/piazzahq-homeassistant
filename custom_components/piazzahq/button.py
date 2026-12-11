"""Reload a screen's display page -- the "have you tried turning it off and on again" button."""
from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PiazzaHQCoordinator
from .api import PiazzaHQError
from .const import DOMAIN
from .entity import PiazzaHQScreenEntity, add_screen_entities


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: PiazzaHQCoordinator = hass.data[DOMAIN][entry.entry_id]
    add_screen_entities(
        hass,
        entry,
        coordinator,
        async_add_entities,
        lambda c, e, device_id, name: [PiazzaHQReloadButton(c, e, device_id, name)],
    )


class PiazzaHQReloadButton(PiazzaHQScreenEntity, ButtonEntity):
    """Reloads the display page on that screen."""

    _attr_device_class = ButtonDeviceClass.RESTART

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry, device_id: str, name: str) -> None:
        super().__init__(coordinator, entry, device_id, name, "reload_display")

    async def async_press(self) -> None:
        try:
            await self.coordinator.client.async_reload_display(self.device_id)
        except PiazzaHQError as err:
            # e.g. pressed twice within five seconds, or the screen is a mirror that is offline
            raise HomeAssistantError(str(err)) from err
