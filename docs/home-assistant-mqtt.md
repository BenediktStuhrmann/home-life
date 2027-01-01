# Home Life entities in Home Assistant

The Home Life app can publish tasks and goals over MQTT. Home Assistant then creates the
device **Home Life** with its entities by itself (MQTT Discovery). Installing, configuring
and updating all happen in the Home Assistant UI; no files have to be copied to `/config`.

> [!WARNING]
> **Trusted home network only.** Home Life has no login of its own, and the MQTT connection
> is not encrypted. Everyone with access to the MQTT broker can read the published titles
> and complete or reopen tasks and goals; everyone who can reach the HTTP API can change and delete everything.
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
| `switch.home_life_task_<id>`, one per task | `Title`, or `Title (Goal)` for a step | `off` = open, `on` = completed |
| `switch.home_life_goal_<id>`, one per goal | `Ziel: Title` | `off` = active, `on` = completed |

- Steps of goals count as tasks, even if the To-dos page hides them. Steps of archived goals
  do not count.
- The next task is the one with the earliest date, either deadline or planned date. Tasks
  without a date come last, oldest first.
- `sensor.home_life_next_task` has the attributes `task_id`, `title`, `due_date`,
  `scheduled_at`, `goal_id` and `goal_title`.
- The button completes whatever is next when Home Life receives the press. Pressing it
  twice completes two tasks.
- Changes are published immediately, and the sensors again every 60 seconds.
- When Home Life stops or loses the broker, the entities become unavailable.

### Task and goal switches

- Turning a switch on completes the task or goal, turning it off reopens it.
- Completing a goal does not complete its steps, and its progress stays the share of
  completed steps, as in the web UI.
- Completed tasks and goals keep their switch, so they can be reopened. Deleting one removes
  its switch. Archiving a goal removes its switch and those of its steps; reactivating it
  brings them back.
- `<id>` is the ID of the task or goal with `_` instead of `-`. It never changes. Editing a
  title only changes the displayed name, unless you renamed the entity in Home Assistant.
- Task attributes: `task_id`, `title`, `goal_id`, `goal_title`, `due_date`, `scheduled_at`,
  `show_in_todos`.
- Goal attributes: `goal_id`, `title`, `status`, `progress_percent`, `task_count`,
  `completed_task_count`, `due_date`, `scheduled_at`.
- If something is deleted while Home Life is not connected, its switch is removed on the
  next connection. For that, the MQTT login must be allowed to read the discovery topics;
  with the Mosquitto app it is. If Home Assistant itself was off at that moment, the switch
  can stay behind as unavailable; delete it under **Settings → Devices & services →
  Entities**.

> [!CAUTION]
> To Home Assistant these are ordinary switches. An action such as "turn off all switches"
> for the whole house, or for the area or device they belong to, reopens or completes all of
> them. Home Assistant may also offer new switches to its voice assistants; check
> **Settings → Voice assistants → Expose** if you do not want that.

To remove the entities, turn `mqtt_enabled` off, restart Home Life and delete the device
under **Settings → Devices & services → MQTT**.

## Show open tasks and goals on a dashboard

Everything here is done in the Home Assistant UI.

An `entity-filter` card shows only what is open. Ticking something off makes it disappear:

1. Open **Developer tools → Template**, paste this and copy the result. It is a finished
   card with all current tasks and goals:

   ```jinja
   type: entity-filter
   conditions:
     - condition: state
       state: "off"
   card:
     type: entities
     title: Offene Aufgaben und Ziele
     show_header_toggle: false
   entities:
   {%- for id in states.switch | map(attribute='entity_id')
       | select('match', 'switch.home_life_(task|goal)_') %}
     - {{ id }}
   {%- endfor %}
   ```

2. Open the dashboard, choose **Edit → Add card → Manual**, replace the content with the
   copied text and save.

The result looks like this:

```yaml
type: entity-filter
conditions:
  - condition: state
    state: "off"
card:
  type: entities
  title: Offene Aufgaben und Ziele
  show_header_toggle: false
entities:
  - switch.home_life_goal_7a1e0b6c_2f4d_4c8e_8b52_91d0c3e5f6a7
  - switch.home_life_task_3f0c1c52_6f0e_4f0e_9a51_0d1f6a1d2b3c
```

- Keep `show_header_toggle: false`. Otherwise the card gets a switch in its title that
  completes everything at once.
- To keep completed ones visible as checked items, use an `entities` card instead: remove
  `conditions` and `card`, and set `type: entities`, `title` and `show_header_toggle: false`
  at the top level.
- While Home Life is not running, its switches are unavailable and the filter card is empty.
- With another `mqtt_instance_id`, replace `home_life` in the template by it, in lower case.

**New tasks are not added to these cards by themselves**, because both need a list of
entities. Repeat the steps or add the entity in the card editor. These places show new
switches without that, but completed ones too:

- The page of the device **Home Life** under **Settings → Devices & services → MQTT**.
- Dashboards that Home Assistant generates from areas. Give the device an area of its own,
  for example "Haushalt", because of the caution above.

If you already use HACS, its third-party card `auto-entities` can do both: list all entities
matching `switch.home_life_task_*` and `switch.home_life_goal_*` with the state `off`.
Home Life does not need it.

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
`home_life/state` (JSON), `home_life/availability` (`online` or `offline`),
`home_life/complete_next_task`, which the button uses, and those of the switches:

| Topic | Payload |
| --- | --- |
| `home_life/set_task` | `{"task_id": "...", "completed": true}`, or `false` to reopen |
| `home_life/set_goal` | `{"goal_id": "...", "completed": true}`, or `false` to reopen |
| `home_life/task_<id>/state`, `home_life/goal_<id>/state` | Published by Home Life: `{"state": "ON", "attributes": {...}}` |

The same rules apply to these commands. Commands for archived goals are ignored with a
warning.
