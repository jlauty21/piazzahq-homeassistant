"""Sensors: the Piazza HQ version, the agenda (next event, events today, reminders today), and each screen's version and display."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PiazzaHQCoordinator
from .const import DOMAIN
from .entity import PiazzaHQHostEntity, PiazzaHQScreenEntity, add_screen_entities


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: PiazzaHQCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            PiazzaHQVersion(coordinator, entry),
            PiazzaHQNextEvent(coordinator, entry),
            PiazzaHQNextEventStart(coordinator, entry),
            PiazzaHQEventsToday(coordinator, entry),
            PiazzaHQRemindersToday(coordinator, entry),
        ]
    )
    add_screen_entities(
        hass,
        entry,
        coordinator,
        async_add_entities,
        lambda c, e, device_id, name: [PiazzaHQScreenVersion(c, e, device_id, name), PiazzaHQScreenDisplay(c, e, device_id, name)],
    )


def _event_start(item: dict | None) -> datetime | None:
    """A timed event's start as a time zone aware datetime (Piazza HQ sends the house's local clock time)."""
    if not item or item.get("all_day") or not item.get("start_time"):
        return None
    naive = dt_util.parse_datetime(f"{item['date']}T{item['start_time']}:00")
    return dt_util.as_local(naive) if naive else None


def _event_attrs(item: dict | None) -> dict[str, Any]:
    if not item:
        return {}
    return {
        "date": item.get("date"),
        "end_date": item.get("end_date"),
        "start_time": item.get("start_time") or None,
        "end_time": item.get("end_time") or None,
        "all_day": item.get("all_day", False),
        "location": item.get("location") or None,
    }


class PiazzaHQVersion(PiazzaHQHostEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "version")

    @property
    def native_value(self) -> str | None:
        return (self._status.get("host") or {}).get("version") or None


class PiazzaHQNextEvent(PiazzaHQHostEntity, SensorEntity):
    """The title of the next event on the household calendar (timed ones first)."""

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "next_event")

    @property
    def available(self) -> bool:
        return super().available and bool(self._agenda)

    @property
    def native_value(self) -> str | None:
        nxt = self._agenda.get("next")
        return (nxt.get("title") or None) if nxt else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return _event_attrs(self._agenda.get("next"))


class PiazzaHQNextEventStart(PiazzaHQHostEntity, SensorEntity):
    """When the next timed event starts -- an automation can trigger a set time before it."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "next_event_start")

    @property
    def available(self) -> bool:
        return super().available and bool(self._agenda)

    @property
    def native_value(self) -> datetime | None:
        return _event_start(self._agenda.get("next"))


class PiazzaHQEventsToday(PiazzaHQHostEntity, SensorEntity):
    _attr_native_unit_of_measurement = "events"

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "events_today")

    @property
    def available(self) -> bool:
        return super().available and bool(self._agenda)

    @property
    def native_value(self) -> int | None:
        today = self._agenda.get("today")
        return today.get("count") if today else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        today = self._agenda.get("today") or {}
        return {"events": today.get("events", [])}


class PiazzaHQRemindersToday(PiazzaHQHostEntity, SensorEntity):
    _attr_native_unit_of_measurement = "reminders"

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "reminders_today")

    @property
    def available(self) -> bool:
        return super().available and bool(self._agenda)

    @property
    def native_value(self) -> int | None:
        reminders = self._agenda.get("reminders")
        return reminders.get("count") if reminders else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        reminders = self._agenda.get("reminders") or {}
        return {"names": reminders.get("names", [])}


class PiazzaHQScreenVersion(PiazzaHQScreenEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry, device_id: str, name: str) -> None:
        super().__init__(coordinator, entry, device_id, name, "screen_version")

    @property
    def native_value(self) -> str | None:
        screen = self._screen
        return (screen.get("version") or None) if screen else None


class PiazzaHQScreenDisplay(PiazzaHQScreenEntity, SensorEntity):
    """The display (profile) this screen is set to show."""

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry, device_id: str, name: str) -> None:
        super().__init__(coordinator, entry, device_id, name, "screen_display")

    @property
    def native_value(self) -> str | None:
        screen = self._screen
        return (screen.get("display_name") or None) if screen else None
