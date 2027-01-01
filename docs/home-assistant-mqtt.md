# Home Life entities in Home Assistant

The Home Life app can publish tasks and goals over MQTT. Home Assistant then creates the
device **Home Life** with its entities by itself (MQTT Discovery). Installing, configuring
and updating all happen in the Home Assistant UI; no files have to be copied to `/config`.

> [!WARNING]
> **Trusted home network only.** Home Life has no login of its own, and the MQTT connection
> is not encrypted. Everyone with access to the MQTT broker can read the published titles
> and complete tasks; everyone who can reach the HTTP API can change and delete everything.
> Never make the broker or Home Life reachable from the internet.

## Set up

Menu names are from a current Home Assistant; older versions say "Add-ons" instead of "Apps".

1. **MQTT broker.** Skip this if MQTT already works in your Home Assistant. Open
   **Settings → Apps → App store**, install **Mosquitto broker** and start it.
2. **MQTT integration.** Open **Settings → Devices & services**. Home Assistant shows
   **MQTT** as discovered: choose **Add** and confirm. Otherwise use **Add integration →
   MQTT**.
3. **Login for Home Life.** Create a user under **Settings → People → Users**, for example
   `home-life-mqtt`. The Mosquitto app accepts Home Assistant users.
4. **Home Life.** Install or update it under **Settings → Apps**, open its
   **Configuration** tab, turn on **Connect to Home Assistant over MQTT** and enter the
   username and password from step 3. Keep the other values when using the Mosquitto app.
   Save and restart Home Life.
5. Open **Settings → Devices & services → MQTT**. The device **Home Life** appears within a
   few seconds.

If it does not, look at the **Log** tab of Home Life. It says whether the broker refused the
login or cannot be reached. Home Life keeps retrying, and its web UI works regardless.

Updates arrive in **Settings → Apps** like those of any other app. The entities are updated
when the new version starts.

## Options

| Option | Default | Meaning |
| --- | --- | --- |
| `mqtt_enabled` | `false` | Turns the connection on |
| `mqtt_host` | `core-mosquitto` | Broker; the default is the Mosquitto app |
| `mqtt_port` | `1883` | Broker port, without TLS |
| `mqtt_username` | empty | Broker login; empty connects anonymously |
| `mqtt_password` | empty | Never written to the log |
| `mqtt_discovery_prefix` | `homeassistant` | Must match the setting of the MQTT integration |
| `mqtt_instance_id` | `home_life` | Start of the topics, unique IDs and entity IDs. Give a second Home Life another one. Changing it creates a new device; delete the old one in Home Assistant |
| `mqtt_device_name` | `Home Life` | Name of the device |

Invalid options turn MQTT off and are reported in the log.

## Entities

| Entity | Name | State |
| --- | --- | --- |
| `sensor.home_life_open_tasks` | Offene Aufgaben | Number of open tasks |
| `sensor.home_life_due_tasks` | Fällige Aufgaben | Open tasks with a deadline of today or earlier |
| `sensor.home_life_active_goals` | Aktive Ziele | Number of active goals |
| `sensor.home_life_completed_goals` | Abgeschlossene Ziele | Number of completed goals, without archived ones |
| `sensor.home_life_next_task` | Nächste Aufgabe | Title of the next task, `unknown` if nothing is open |
| `button.home_life_complete_next_task` | Nächste Aufgabe erledigen | Completes the next task |

- Steps of goals count as tasks, even if the To-dos page hides them. Steps of archived goals
  do not count.
- The next task is the one with the earliest date, either deadline or planned date. Tasks
  without a date come last, oldest first.
- `sensor.home_life_next_task` has the attributes `task_id`, `title`, `due_date`,
  `scheduled_at`, `goal_id` and `goal_title`.
- The button completes whatever is next when Home Life receives the press. Pressing it
  twice completes two tasks.
- Changes are published immediately, and everything again every 60 seconds.
- When Home Life stops or loses the broker, the entities become unavailable.

To remove the entities, turn `mqtt_enabled` off, restart Home Life and delete the device
under **Settings → Devices & services → MQTT**.

## Complete a specific task

Publish its ID to `home_life/complete_task`, for example in an automation:

```yaml
action: mqtt.publish
data:
  topic: home_life/complete_task
  payload: '{"task_id": "3f0c1c52-6f0e-4f0e-9a51-0d1f6a1d2b3c"}'
```

Do not set `retain`; retained commands are ignored. Unknown IDs and invalid payloads only
cause a warning in the log of Home Life. Completing a completed task changes nothing.

With another `mqtt_instance_id`, the topic starts with that ID. The other topics are
`home_life/state` (JSON), `home_life/availability` (`online` or `offline`) and
`home_life/complete_next_task`, which the button uses.
