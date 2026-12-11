"""Is each screen online -- a real reading from Piazza HQ's own check-ins, not a guess."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PiazzaHQCoordinator
from .const import DOMAIN
from .entity import PiazzaHQScreenEntity, add_screen_entities


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: PiazzaHQCoordinator = hass.data[DOMAIN][entry.entry_id]
    add_screen_entities(
        hass,
        entry,
        coordinator,
        async_add_entities,
        lambda c, e, device_id, name: [PiazzaHQScreenOnline(c, e, device_id, name)],
    )


class PiazzaHQScreenOnline(PiazzaHQScreenEntity, BinarySensorEntity):
    """On while the screen has checked in recently."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry, device_id: str, name: str) -> None:
        super().__init__(coordinator, entry, device_id, name, "screen_online")

    @property
    def is_on(self) -> bool | None:
        screen = self._screen
        return bool(screen.get("online")) if screen else None
