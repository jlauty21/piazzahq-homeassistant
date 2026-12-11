# Piazza HQ for Home Assistant

A custom Home Assistant integration for [Piazza HQ](https://piazzahq.com) —
the always-on calendar/family-hub display for Raspberry Pi, Windows, and
Docker. Lets Home Assistant turn a Piazza HQ screen's TV/monitor on or off,
switch a display to a saved layout (which also switches its light/dark
theme), and put a message on the wall from any automation. It also reads
back from Piazza HQ: whether each screen is online, the next event on the
household calendar, today's events and reminders.

This is a third way to connect Home Assistant to Piazza HQ, alongside the
`rest_command:` YAML door and the MQTT Discovery door already built into
Piazza HQ itself (Settings → Home Assistant Control). All three reach the
same screen power and layout actions — pick whichever fits your setup. (Only
this integration also has the sensors, the calendar and the message action
below.) **Don't
run this integration and the MQTT door at the same time for the same
device** — you'd get duplicate entities for the same screens and displays.

## What you get

- One **switch** per screen that has TV/monitor control configured in
  Piazza HQ — power on/off.
- One **select** per display — its options are your saved layouts in Piazza
  HQ; picking one applies that layout (and its theme) to the display.

- One **online** indicator, one **display** sensor (which display it shows),
  one **version** sensor and one **Reload display** button per screen.
- A **Piazza HQ** device with its **version**, and the agenda: **Next
  event** (the title; the time, place and all-day flag are attributes),
  **Next event starts** (a timestamp, so an automation can trigger "30
  minutes before"), **Events today** and **Reminders today** (counts, with
  the titles as attributes).
- A **calendar** entity with the same events the wall shows, so Home
  Assistant's calendar view, calendar triggers and `calendar.get_events`
  all work.
- Three actions: **piazzahq.notify** shows a message on the wall displays,
  **piazzahq.clear_notification** takes it down, and **piazzahq.show** pops a
  camera or a photo up on the wall for a while.

The power switch and the layout select are command-only. Piazza HQ can't reliably report whether a TV is
actually on (most remotes have no "are you on" signal to ask), and there's
no stored record of which saved layout is currently active on a display —
so those two show up in Home Assistant as **assumed state**, the same
honest limitation the `rest_command:` and MQTT doors already have. The
online indicator, versions and the agenda are real readings, refreshed
every minute.

### Showing a message on the wall

```yaml
action: piazzahq.notify
data:
  title: Garage
  message: The door has been open for 10 minutes
  tag: garage-door      # sending the same tag again replaces the message
  seconds: 300          # 0 keeps it up until someone dismisses it (default 120)
  phone: false          # true also sends it to phones with Piazza HQ alerts on
```

`piazzahq.clear_notification` with the same `tag` takes it down early. The
message appears in the same banner as Home Assistant alerts; Settings →
Notification delivery in Piazza HQ can turn "Home automation messages" off per
destination.

### Popping a camera up when the doorbell rings

```yaml
action: piazzahq.show
data:
  camera: Front Door   # a camera set up in Piazza HQ, by name
  seconds: 30          # 5 to 600 (default 30); a tap on the wall closes it sooner
  # photo: The Dog     # or a photo from the Piazza HQ library, instead of a camera
  # title: Doorbell    # a caption for a photo
  # screen: Kitchen    # only this screen; leave it out for every screen on the Piazza HQ
```

Put it in an automation triggered by the doorbell, a motion sensor or anything
else. Piazza HQ can also do this on its own, without an automation: Settings →
Alerts lets a rule pop a camera up or switch the screen to another display
while a Home Assistant condition holds.

New screens, displays, or saved layouts added in Piazza HQ after setup
appear automatically within a minute or so — no need to reload the
integration by hand.

## Installation

### Via HACS (custom repository)

1. In Home Assistant, open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/jlauty21/piazzahq-homeassistant`, category
   **Integration**.
3. Find "Piazza HQ" in HACS and install it.
4. Restart Home Assistant.

### Manual

Copy `custom_components/piazzahq` into your Home Assistant config's
`custom_components/` folder, then restart Home Assistant.

## Setup

1. In Piazza HQ, go to **Settings → Home Assistant Control** and tap
   **Generate Token**.
2. In Home Assistant, go to **Settings → Devices & Services → Add
   Integration**, search for **Piazza HQ**.
3. Enter the device's IP address (its port defaults to `3000`) and paste in
   the token from step 1.

The status, agenda, calendar and message features need Piazza HQ 1.96 or
newer. On an older Piazza HQ the switches and selects keep working and the
newer entities show as unavailable until it is updated.

If you have more than one Piazza HQ device (a host and mirror displays),
add each one as its own integration entry.

## License

MIT — see [LICENSE](LICENSE).
