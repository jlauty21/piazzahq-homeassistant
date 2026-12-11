"""Shared bases: entities that belong to the Piazza HQ device itself, and to one of its screens."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import PiazzaHQCoordinator
from .const import DOMAIN, MANUFACTURER


class PiazzaHQHostEntity(CoordinatorEntity[PiazzaHQCoordinator]):
    """Something about the Piazza HQ device as a whole (its version, the agenda)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_host_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Piazza HQ",
            manufacturer=MANUFACTURER,
            model="Host",
        )

    @property
    def _status(self) -> dict:
        return self.coordinator.data.status or {}

    @property
    def _agenda(self) -> dict:
        return self.coordinator.data.agenda or {}


class PiazzaHQScreenEntity(CoordinatorEntity[PiazzaHQCoordinator]):
    """Something about one screen. Unavailable when the status no longer lists it."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry, device_id: str, name: str, key: str) -> None:
        super().__init__(coordinator)
        self.device_id = device_id
        self._attr_unique_id = f"{entry.entry_id}_{device_id}_{key}"
        self._attr_translation_key = key
        # Same device identifiers as the power switch, so everything about one
        # screen sits together on one device page.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=name,
            manufacturer=MANUFACTURER,
            model="Screen",
        )

    @property
    def _screen(self) -> dict | None:
        for screen in (self.coordinator.data.status or {}).get("screens", []):
            if screen.get("device_id") == self.device_id:
                return screen
        return None

    @property
    def available(self) -> bool:
        return super().available and self._screen is not None


def add_screen_entities(hass, entry: ConfigEntry, coordinator: PiazzaHQCoordinator, async_add_entities, factory) -> None:
    """Add entities for every screen in the status now, and for any that show up later.

    factory(coordinator, entry, device_id, name) -> list of entities for that screen.
    """
    known: set[str] = set()

    def _add_new() -> None:
        fresh = []
        for screen in (coordinator.data.status or {}).get("screens", []):
            device_id = screen.get("device_id")
            if device_id and device_id not in known:
                known.add(device_id)
                fresh.extend(factory(coordinator, entry, device_id, screen.get("name") or device_id))
        if fresh:
            async_add_entities(fresh)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))
