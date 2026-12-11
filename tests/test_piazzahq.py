"""The Piazza HQ integration against a real Home Assistant core and a fake Piazza HQ (aiohttp mocked).

Covers what a household sees: the entities that appear, what they read, what the services and the
button send back, and that a Piazza HQ too old to know the newer routes does not take the older
switches and selects down.
"""
from datetime import datetime

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.piazzahq.const import CONF_TOKEN, DOMAIN

HOST = "192.0.2.10"
BASE = f"http://{HOST}:3000"

SCREENS = [{"device_id": "scr1", "name": "Kitchen"}]
DISPLAYS = [{"slug": "main", "name": "Main Display"}]
LAYOUTS = [{"id": 1, "name": "Dinner"}]
STATUS = {
    "host": {"version": "1.96.0", "device_id": "host1"},
    "screens": [
        {"device_id": "scr1", "name": "Kitchen", "online": True, "version": "1.96.0", "display_slug": "main", "display_name": "Main Display"},
        {"device_id": "scr2", "name": "Garage TV", "online": False, "version": "1.95.5", "display_slug": "", "display_name": ""},
    ],
    "displays": DISPLAYS,
}
NEXT = {"title": "Dentist", "date": "2026-12-11", "end_date": "2026-12-11", "start_time": "09:30", "end_time": "10:15", "all_day": False, "location": "Main St"}
AGENDA = {
    "date": "2026-12-10",
    "now": None,
    "next": NEXT,
    "today": {"count": 2, "events": [{"title": "Soccer", "all_day": False}, {"title": "Picture day", "all_day": True}]},
    "reminders": {"count": 1, "names": ["Trash"]},
}


JSON = {"Content-Type": "application/json"}   # the real Piazza HQ sends this; the client relies on it


def mock_piazza(aioclient_mock, status=STATUS, agenda=AGENDA):
    aioclient_mock.get(f"{BASE}/api/automation/screens", json=SCREENS, headers=JSON)
    aioclient_mock.get(f"{BASE}/api/automation/displays", json=DISPLAYS, headers=JSON)
    aioclient_mock.get(f"{BASE}/api/automation/saved-layouts", json=LAYOUTS, headers=JSON)
    if status is None:
        aioclient_mock.get(f"{BASE}/api/automation/status", status=404)
    else:
        aioclient_mock.get(f"{BASE}/api/automation/status", json=status, headers=JSON)
    if agenda is None:
        aioclient_mock.get(f"{BASE}/api/automation/agenda", status=404)
    else:
        aioclient_mock.get(f"{BASE}/api/automation/agenda", json=agenda, headers=JSON)
    aioclient_mock.post(f"{BASE}/api/automation/notify", json={"ok": True}, headers=JSON)
    aioclient_mock.post(f"{BASE}/api/automation/notify/clear", json={"ok": True}, headers=JSON)
    aioclient_mock.post(f"{BASE}/api/automation/show", json={"ok": True, "delivered": 1}, headers=JSON)
    aioclient_mock.post(f"{BASE}/api/screens/scr1/reload-display", json={"ok": True}, headers=JSON)


async def setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST, CONF_PORT: 3000, CONF_TOKEN: "tok"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def posts(aioclient_mock, path):
    return [call for call in aioclient_mock.mock_calls if call[0] == "POST" and str(call[1]).endswith(path)]


async def test_entities_appear_and_read_what_piazza_reports(hass: HomeAssistant, aioclient_mock) -> None:
    mock_piazza(aioclient_mock)
    await setup(hass)

    assert hass.states.get("sensor.piazza_hq_version").state == "1.96.0"
    nxt = hass.states.get("sensor.piazza_hq_next_event")
    assert nxt.state == "Dentist"
    assert nxt.attributes["location"] == "Main St"
    assert nxt.attributes["start_time"] == "09:30"
    start = hass.states.get("sensor.piazza_hq_next_event_starts")
    local = datetime.fromisoformat(start.state).astimezone(dt_util.DEFAULT_TIME_ZONE)
    assert (local.year, local.month, local.day, local.hour, local.minute) == (2026, 12, 11, 9, 30)
    today = hass.states.get("sensor.piazza_hq_events_today")
    assert today.state == "2" and len(today.attributes["events"]) == 2
    rem = hass.states.get("sensor.piazza_hq_reminders_today")
    assert rem.state == "1" and rem.attributes["names"] == ["Trash"]

    # every screen in the status gets an online indicator, not just the ones with TV control
    assert hass.states.get("binary_sensor.kitchen_online").state == "on"
    assert hass.states.get("binary_sensor.garage_tv_online").state == "off"
    assert hass.states.get("sensor.kitchen_display").state == "Main Display"
    assert hass.states.get("sensor.garage_tv_version").state == "1.95.5"
    assert hass.states.get("button.kitchen_reload_display") is not None
    # the older entities are still there
    assert hass.states.get("switch.kitchen_power") is not None
    assert hass.states.get("select.main_display_layout") is not None


async def test_calendar_entity_shows_the_next_event_and_answers_range_requests(hass: HomeAssistant, aioclient_mock) -> None:
    mock_piazza(aioclient_mock)
    aioclient_mock.get(
        f"{BASE}/api/automation/events",
        json=[
            NEXT,
            {"title": "Picture day", "date": "2026-12-12", "end_date": "2026-12-13", "start_time": "", "end_time": "", "all_day": True, "location": ""},
        ],
        headers=JSON,
    )
    await setup(hass)

    cal = hass.states.get("calendar.piazza_hq_calendar")
    assert cal is not None
    assert cal.attributes["message"] == "Dentist"

    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": "calendar.piazza_hq_calendar", "start_date_time": "2026-12-10T00:00:00-08:00", "end_date_time": "2026-12-20T00:00:00-08:00"},
        blocking=True,
        return_response=True,
    )
    events = result["calendar.piazza_hq_calendar"]["events"]
    assert [e["summary"] for e in events] == ["Dentist", "Picture day"]
    # an all-day event ends the day AFTER its last day, the way Home Assistant expects
    picture = events[1]
    assert picture["start"] == "2026-12-12" and picture["end"] == "2026-12-14"
    query = [c for c in aioclient_mock.mock_calls if "/api/automation/events" in str(c[1])][0]
    assert "from=2026-12-10" in str(query[1]) and "to=2026-12-20" in str(query[1])


async def test_notify_and_clear_services_send_what_was_asked(hass: HomeAssistant, aioclient_mock) -> None:
    mock_piazza(aioclient_mock)
    await setup(hass)

    await hass.services.async_call(
        DOMAIN, "notify", {"message": "Dinner is ready", "title": "Kitchen", "tag": "dinner", "seconds": 30}, blocking=True
    )
    sent = posts(aioclient_mock, "/api/automation/notify")
    assert len(sent) == 1
    assert sent[0][2] == {"message": "Dinner is ready", "phone": False, "title": "Kitchen", "tag": "dinner", "seconds": 30}

    await hass.services.async_call(DOMAIN, "notify", {"message": "Plain"}, blocking=True)
    assert posts(aioclient_mock, "/api/automation/notify")[1][2] == {"message": "Plain", "phone": False}

    await hass.services.async_call(DOMAIN, "clear_notification", {"tag": "dinner"}, blocking=True)
    assert posts(aioclient_mock, "/api/automation/notify/clear")[0][2] == {"tag": "dinner"}


async def test_show_service_pops_a_camera_or_photo_up_and_wants_one_of_them(hass: HomeAssistant, aioclient_mock) -> None:
    mock_piazza(aioclient_mock)
    await setup(hass)

    await hass.services.async_call(DOMAIN, "show", {"camera": "Front Door", "seconds": 20, "screen": "Kitchen"}, blocking=True)
    await hass.services.async_call(DOMAIN, "show", {"photo": "The Dog", "title": "Good boy"}, blocking=True)
    sent = posts(aioclient_mock, "/api/automation/show")
    assert sent[0][2] == {"camera": "Front Door", "seconds": 20, "screen": "Kitchen"}
    assert sent[1][2] == {"photo": "The Dog", "title": "Good boy"}

    with pytest.raises(Exception):                                  # neither: refused before anything is sent
        await hass.services.async_call(DOMAIN, "show", {"seconds": 20}, blocking=True)
    with pytest.raises(Exception):                                  # both: refused too
        await hass.services.async_call(DOMAIN, "show", {"camera": "a", "photo": "b"}, blocking=True)
    with pytest.raises(Exception):                                  # outside what Piazza HQ allows
        await hass.services.async_call(DOMAIN, "show", {"camera": "a", "seconds": 2}, blocking=True)
    assert len(posts(aioclient_mock, "/api/automation/show")) == 2


async def test_the_bearer_token_goes_with_every_request(hass: HomeAssistant, aioclient_mock) -> None:
    mock_piazza(aioclient_mock)
    await setup(hass)
    await hass.services.async_call(DOMAIN, "notify", {"message": "x"}, blocking=True)
    assert all(call[3].get("Authorization") == "Bearer tok" for call in aioclient_mock.mock_calls)


async def test_reload_button_posts_to_the_screen_and_a_refusal_is_reported(hass: HomeAssistant, aioclient_mock) -> None:
    mock_piazza(aioclient_mock)
    await setup(hass)

    await hass.services.async_call("button", "press", {"entity_id": "button.kitchen_reload_display"}, blocking=True)
    assert len(posts(aioclient_mock, "/api/screens/scr1/reload-display")) == 1

    aioclient_mock.clear_requests()
    # the first matching mock wins, so the refusal goes in before the usual replies
    aioclient_mock.post(f"{BASE}/api/screens/scr1/reload-display", status=429, json={"error": "Just reloaded"}, headers=JSON)
    mock_piazza(aioclient_mock)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("button", "press", {"entity_id": "button.kitchen_reload_display"}, blocking=True)


async def test_an_older_piazza_hq_without_the_new_routes_keeps_its_switches_and_selects(hass: HomeAssistant, aioclient_mock) -> None:
    mock_piazza(aioclient_mock, status=None, agenda=None)
    await setup(hass)

    assert hass.states.get("switch.kitchen_power") is not None
    assert hass.states.get("select.main_display_layout") is not None
    # nothing to read for these, so they say so instead of showing a wrong value
    assert hass.states.get("sensor.piazza_hq_next_event").state == "unavailable"
    assert hass.states.get("sensor.piazza_hq_version").state == "unknown"
    assert hass.states.get("binary_sensor.kitchen_online") is None   # no status, so no screens to list


async def test_services_go_away_when_the_integration_is_removed(hass: HomeAssistant, aioclient_mock) -> None:
    mock_piazza(aioclient_mock)
    entry = await setup(hass)
    assert hass.services.has_service(DOMAIN, "notify")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not hass.services.has_service(DOMAIN, "notify")
