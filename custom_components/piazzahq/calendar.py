"""The household calendar as a Home Assistant calendar entity (the same events the wall shows)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PiazzaHQCoordinator
from .api import PiazzaHQError
from .const import DOMAIN
from .entity import PiazzaHQHostEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: PiazzaHQCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PiazzaHQCalendar(coordinator, entry)])


def _to_event(item: dict) -> CalendarEvent | None:
    """One of Piazza HQ's events as a CalendarEvent. All-day events end the day AFTER their last day, as Home Assistant expects."""
    try:
        if item.get("all_day") or not item.get("start_time"):
            start = date.fromisoformat(item["date"])
            end = date.fromisoformat(item.get("end_date") or item["date"]) + timedelta(days=1)
            return CalendarEvent(start=start, end=end, summary=item.get("title") or "", location=item.get("location") or None)
        start_naive = dt_util.parse_datetime(f"{item['date']}T{item['start_time']}:00")
        end_day = item.get("end_date") or item["date"]
        end_naive = dt_util.parse_datetime(f"{end_day}T{item.get('end_time') or item['start_time']}:00")
        if not start_naive or not end_naive:
            return None
        start, end = dt_util.as_local(start_naive), dt_util.as_local(end_naive)
        if end <= start:
            end = start + timedelta(hours=1)   # an event with no end time
        return CalendarEvent(start=start, end=end, summary=item.get("title") or "", location=item.get("location") or None)
    except (KeyError, ValueError):
        return None


class PiazzaHQCalendar(PiazzaHQHostEntity, CalendarEntity):
    """On when an event is happening now; otherwise shows the next one."""

    def __init__(self, coordinator: PiazzaHQCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "calendar")

    @property
    def event(self) -> CalendarEvent | None:
        item = self._agenda.get("now") or self._agenda.get("next")
        return _to_event(item) if item else None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        first = dt_util.as_local(start_date).date().isoformat()
        last = dt_util.as_local(end_date).date().isoformat()
        try:
            items = await self.coordinator.client.async_get_events(first, last)
        except PiazzaHQError:
            return []
        events = [e for e in (_to_event(i) for i in items) if e is not None]
        # the range is whole days; keep only what overlaps the exact window asked for
        out = []
        for e in events:
            e_start = e.start if isinstance(e.start, datetime) else dt_util.start_of_local_day(e.start)
            e_end = e.end if isinstance(e.end, datetime) else dt_util.start_of_local_day(e.end)
            if e_end > start_date and e_start < end_date:
                out.append(e)
        return out
