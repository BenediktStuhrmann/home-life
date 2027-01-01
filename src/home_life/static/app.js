import {
  breadcrumb,
  deadlineText,
  duplicateText,
  findDuplicate,
  isoToday,
  joinSchedule,
  pageHeading,
  parseRoute,
  progressText,
  scheduleText,
  splitSchedule,
  stepEntries,
  todoEntries,
} from "./presentation.js";

const byId = (id) => document.getElementById(id);
const errorMessage = byId("error");
const notice = byId("notice");

const STATUS_LABELS = { active: "Aktiv", completed: "Abgeschlossen", archived: "Archiviert" };

// The last known server state: the tasks of all scopes, and all goals.
let tasks = [];
let goals = [];
let loaded = false;
// The open form, {hash, element}. It is built once per visit, so that reloading the data
// does not discard what the user is typing.
let form = null;
// The hash of the page on screen, to notice when a render shows another one.
let shownHash = null;

const findGoal = (id) => goals.find((goal) => goal.id === id);
const findTask = (id) => tasks.find((task) => task.id === id);

/* Server access */

class RequestError extends Error {
  constructor(status) {
    super(`Request failed (${status})`);
    this.status = status;
  }
}

function apiUrl(path) {
  // Home Assistant ingress may serve us below a path without a trailing slash.
  // Build API URLs from that mount point instead of resolving against the HA root.
  const mountPath = window.location.pathname.endsWith("/")
    ? window.location.pathname
    : `${window.location.pathname}/`;
  return new URL(path.replace(/^\/+/, ""), `${window.location.origin}${mountPath}`);
}

async function request(path, method = "GET", body) {
  const response = await fetch(apiUrl(path), {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body && JSON.stringify(body),
  });
  if (!response.ok) throw new RequestError(response.status);
  return response.status === 204 ? null : response.json();
}

function describe(error) {
  if (error.status === 409) return "Diesen Titel gibt es hier bereits. Bitte einen anderen wählen.";
  if (error.status === 404) return "Der Eintrag wurde inzwischen gelöscht.";
  if (error.status === 422) return "Bitte die Eingaben prüfen.";
  return "Das hat nicht geklappt. Bitte erneut versuchen.";
}

async function load() {
  const [taskList, goalList] = await Promise.all([request("api/tasks"), request("api/goals")]);
  tasks = taskList.tasks;
  goals = goalList.goals;
  loaded = true;
}

/**
 * Run an action, then reload everything; the server state always wins. `onSuccess` gets
 * the action's result and can navigate before the new state is shown.
 */
async function run(action, onSuccess = () => {}) {
  let failure = null;
  let result;
  try {
    result = await action();
  } catch (error) {
    failure = error;
  }
  const succeeded = !failure;
  try {
    await load();
  } catch (error) {
    failure ??= error;
  }
  if (succeeded) onSuccess(result);
  byId("loading").hidden = true;
  render();
  // After losing a race the form already explains the duplicate.
  if (failure?.status === 409 && byId("duplicate-hint")?.textContent) failure = null;
  errorMessage.textContent = failure ? describe(failure) : "";
  errorMessage.hidden = !failure;
  if (failure) errorMessage.scrollIntoView({ block: "center" });
}

/** Change an item directly on its card or page. */
function patch(path, changes) {
  notice.textContent = "";
  return run(() => request(path, "PATCH", changes));
}

/* Navigation. See parseRoute() for the addresses. */

/** Leave a form or a deleted item, without keeping it in the browser history. */
function leaveTo(hash, message = "") {
  location.replace(hash);
  notice.textContent = message;
}

/* Building elements */

function create(tag, properties = {}, ...children) {
  const element = Object.assign(document.createElement(tag), properties);
  element.append(...children);
  return element;
}

/** `key` lets a control keep the keyboard focus when its card is rendered again. */
function withKey(element, key) {
  element.dataset.key = key;
  return element;
}

function button(text, label, onClick, className = "quiet") {
  const element = create("button", { type: "button", className, ariaLabel: label }, text);
  element.addEventListener("click", onClick);
  return withKey(element, label);
}

const link = (text, href, className = "", label = null) =>
  create("a", { href, className, ariaLabel: label }, text);

const meta = (text) => create("p", { className: "meta" }, text);

const goalHash = (goal) => `#/goals/${goal.id}`;

/** A checkbox with visible text that says what ticking it means. */
function completionControl(item, text, checked, onChange) {
  const checkbox = create("input", {
    type: "checkbox",
    checked,
    ariaLabel: `${text}: ${item.title}`,
  });
  checkbox.addEventListener("change", () => onChange(checkbox.checked));
  return create("label", { className: "check" }, withKey(checkbox, `done ${item.id}`), text);
}

/** The deadline and the planned date of a task or goal, as far as they are set. */
function renderDates(item, finished) {
  const dates = [];
  if (item.due_date) {
    const deadline = meta(deadlineText(item.due_date, finished));
    deadline.classList.toggle("overdue", !finished && item.due_date < isoToday());
    dates.push(deadline);
  }
  if (item.scheduled_at) dates.push(meta(scheduleText(item.scheduled_at)));
  return dates;
}

function renderProgress(goal) {
  const label = `Fortschritt: ${goal.title}`;
  return create(
    "div",
    { className: "progress" },
    create("progress", { max: 100, value: goal.progress_percent, ariaLabel: label }),
    meta(progressText(goal)),
  );
}

/** What an item is and how far it got, for example "Schritt · Offen". */
const kicker = (type, status) =>
  create(
    "p",
    { className: "kicker" },
    create("span", { className: `type type-${type.toLowerCase()}` }, type),
    ` ${status}`,
  );

/* Deleting */

async function confirmDelete(heading, text) {
  const dialog = byId("delete-dialog");
  byId("delete-heading").textContent = heading;
  byId("delete-text").textContent = text;
  // Closing with Escape keeps the previous value.
  dialog.returnValue = "";
  dialog.showModal();
  await new Promise((resolve) => dialog.addEventListener("close", resolve, { once: true }));
  return dialog.returnValue === "delete";
}

async function deleteTask(task) {
  const type = task.goal_id ? "Schritt" : "To-do";
  if (!(await confirmDelete(`${type} löschen?`, `„${task.title}“ wird endgültig gelöscht.`))) return;
  run(
    () => request(`api/tasks/${task.id}`, "DELETE"),
    () => (notice.textContent = `„${task.title}“ gelöscht.`),
  );
}

async function deleteGoal(goal) {
  const count = goal.task_count;
  const steps = count === 1 ? " und sein Schritt werden" : ` und alle ${count} Schritte werden`;
  const text = `„${goal.title}“${count ? steps : " wird"} endgültig gelöscht.`;
  const hint = goal.status === "archived" ? "" : " Zum Aufbewahren könnt ihr es stattdessen archivieren.";
  if (!(await confirmDelete("Ziel löschen?", text + hint))) return;
  run(
    () => request(`api/goals/${goal.id}`, "DELETE"),
    () => leaveTo("#/goals", `Ziel „${goal.title}“ gelöscht.`),
  );
}

/* Cards */

/** `inGoal`: on the page of its goal, as opposed to the to-dos. */
function renderTask(task, inGoal) {
  const goal = findGoal(task.goal_id);
  const card = create(
    "li",
    { className: task.completed ? "card done" : "card" },
    kicker(goal ? "Schritt" : "To-do", task.completed ? "Erledigt" : "Offen"),
    create("p", { className: "card-title" }, task.title),
  );
  if (goal && !inGoal) {
    card.append(link(`Ziel: ${goal.title}`, goalHash(goal), "parent-goal"));
  }
  card.append(...renderDates(task, task.completed));
  if (inGoal) {
    card.append(meta(task.show_in_todos ? "Wird als To-do angezeigt" : "Nur hier beim Ziel sichtbar"));
  }
  const editHash = inGoal
    ? `${goalHash(goal)}/steps/${task.id}/edit`
    : `#/tasks/${task.id}/edit`;
  card.append(
    create(
      "div",
      { className: "card-actions" },
      completionControl(task, "Erledigt", task.completed, (completed) =>
        patch(`api/tasks/${task.id}`, { completed }),
      ),
      link("Bearbeiten", editHash, "button quiet", `Bearbeiten: ${task.title}`),
      button("Löschen", `Löschen: ${task.title}`, () => deleteTask(task), "quiet danger"),
    ),
  );
  return card;
}

const setGoalStatus = (goal, status) => patch(`api/goals/${goal.id}`, { status });

/** `asTodo`: among the to-dos, where a goal can be ticked off like a task. */
function renderGoal(goal, asTodo) {
  const completed = goal.status === "completed";
  const status = asTodo && !completed ? "Offen" : STATUS_LABELS[goal.status];
  const card = create(
    "li",
    { className: asTodo && completed ? "card done" : "card" },
    kicker("Ziel", status),
    create("p", { className: "card-title" }, link(goal.title, goalHash(goal))),
    ...renderDates(goal, goal.status !== "active"),
  );
  if (!asTodo && goal.show_in_todos && goal.status !== "archived") {
    card.append(meta("Wird als To-do angezeigt"));
  }
  const actions = create("div", { className: "card-actions" });
  if (asTodo) {
    actions.append(
      completionControl(goal, "Ziel abgeschlossen", completed, (checked) =>
        setGoalStatus(goal, checked ? "completed" : "active"),
      ),
    );
  }
  actions.append(link("Ziel öffnen", goalHash(goal), "button quiet", `Ziel öffnen: ${goal.title}`));
  if (!asTodo) {
    actions.append(
      link("Bearbeiten", `${goalHash(goal)}/edit`, "button quiet", `Bearbeiten: ${goal.title}`),
    );
  }
  card.append(renderProgress(goal), actions);
  return card;
}

/* Pages */

function fillSection(id, cards) {
  const section = byId(id);
  section.hidden = cards.length === 0;
  section.querySelector(".count").textContent = `(${cards.length})`;
  section.querySelector("ul").replaceChildren(...cards);
}

function renderTodosPage() {
  const { open, completed } = todoEntries(tasks, goals);
  const renderEntry = ({ task, goal }) => (task ? renderTask(task, false) : renderGoal(goal, true));
  fillSection("todos-open", open.map(renderEntry));
  fillSection("todos-completed", completed.map(renderEntry));
  byId("todos-empty").hidden = open.length > 0;
  byId("todos-empty").querySelector("p").textContent = completed.length
    ? "Alles erledigt. Steht noch etwas an?"
    : "Noch keine To-dos. Was ist als Nächstes zu tun?";
}

function renderGoalsPage() {
  byId("goals-empty").hidden = goals.length > 0;
  for (const status of Object.keys(STATUS_LABELS)) {
    const matching = goals.filter((goal) => goal.status === status);
    fillSection(`goals-${status}`, matching.map((goal) => renderGoal(goal, false)));
  }
}

function renderGoalPage(goal) {
  const heading = create("h1", { tabIndex: -1 }, goal.title);
  const header = [kicker("Ziel", STATUS_LABELS[goal.status]), heading];
  if (goal.description) {
    header.push(create("p", { className: "description" }, goal.description));
  }
  const dates = renderDates(goal, goal.status !== "active");
  header.push(...(dates.length ? dates : [meta("Kein Datum festgelegt")]));
  if (goal.show_in_todos && goal.status !== "archived") header.push(meta("Wird als To-do angezeigt"));

  const actions = create("div", { className: "actions" });
  if (goal.status === "active") {
    actions.append(
      button("Ziel abschließen", "Ziel abschließen", () => setGoalStatus(goal, "completed"), ""),
    );
  } else {
    actions.append(
      button("Wieder aktivieren", "Wieder aktivieren", () => setGoalStatus(goal, "active"), ""),
    );
  }
  actions.append(link("Ziel bearbeiten", `${goalHash(goal)}/edit`, "button secondary"));
  if (goal.status !== "archived") {
    actions.append(
      button("Archivieren", "Archivieren", () => setGoalStatus(goal, "archived"), "secondary"),
    );
  }
  actions.append(button("Ziel löschen", "Ziel löschen", () => deleteGoal(goal), "secondary danger"));
  byId("goal-header").replaceChildren(...header, renderProgress(goal), actions);

  const { open, completed } = stepEntries(tasks, goal.id);
  byId("add-step").href = `${goalHash(goal)}/steps/new`;
  byId("steps-intro").textContent = `Alle Schritte hier gehören zum Ziel „${goal.title}“.`;
  byId("steps-empty").hidden = open.length > 0;
  byId("steps-empty").textContent = completed.length
    ? "Alle Schritte sind erledigt. Ihr könnt das Ziel abschließen oder einen weiteren Schritt hinzufügen."
    : "Noch keine Schritte. Fügt den ersten hinzu oder schließt das Ziel direkt ab.";
  if (goal.status !== "active" && !completed.length) {
    byId("steps-empty").textContent = "Dieses Ziel hat keine Schritte.";
  } else if (goal.status !== "active") {
    byId("steps-empty").textContent = "Alle Schritte sind erledigt.";
  }
  fillSection("steps-open", open.map((entry) => renderTask(entry.task, true)));
  fillSection("steps-completed", completed.map((entry) => renderTask(entry.task, true)));
}

/* Forms */

/** Clone a form template and fill in the fields that exist in `values`. */
function buildForm(templateId, values, dueHelp) {
  const element = byId(templateId).content.firstElementChild.cloneNode(true);
  element
    .querySelector("[data-dates]")
    .replaceWith(byId("dates-section").content.firstElementChild.cloneNode(true));
  element.querySelector("#due-help").textContent = dueHelp;
  if (element.elements.goal_id) {
    const choices = goals.filter((g) => g.status !== "archived" || g.id === values.goal_id);
    element.elements.goal_id.append(
      new Option("Kein Ziel", ""),
      ...choices.map((goal) => new Option(goal.title, goal.id)),
    );
  }
  element.elements.status?.append(
    ...Object.entries(STATUS_LABELS).map(([value, label]) => new Option(label, value)),
  );

  const { date, time } = splitSchedule(values.scheduled_at);
  const fields = { ...values, scheduled_date: date, scheduled_time: time };
  for (const [name, value] of Object.entries(fields)) {
    const field = element.elements[name];
    if (field?.type === "checkbox") field.checked = value;
    else if (field) field.value = value ?? "";
  }
  return element;
}

/** The request body. Empty optional fields become null, disabled ones are left out. */
function formValues(element) {
  const values = {};
  for (const field of element.elements) {
    if (!field.name || field.disabled) continue;
    if (field.type === "checkbox") values[field.name] = field.checked;
    else values[field.name] = field.name === "title" ? field.value : field.value || null;
  }
  const { scheduled_date: date, scheduled_time: time, ...others } = values;
  return { ...others, scheduled_at: joinSchedule(date, time) };
}

/** `save` gets the field values, `onSaved` the saved item and the clicked button. */
function connectForm(element, parent, save, onSaved) {
  let pending = false;
  element.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (pending) return;
    pending = true;
    await run(
      () => save(formValues(element)),
      (saved) => {
        // The user may have left the form while it was being saved.
        if (form?.element === element) onSaved(saved, event.submitter);
      },
    );
    pending = false;
  });
  element.querySelector("[data-cancel]").addEventListener("click", () => {
    leaveTo(parent);
    render();
  });
  element.addEventListener("input", updateForm);
}

/** Say where a task went, if it is not on the page that opens after saving. */
function savedText(task, { section, goalId }) {
  const goal = findGoal(task.goal_id);
  const text = `„${task.title}“ gespeichert.`;
  if (section === "todos" && !task.show_in_todos) {
    return `${text} Zu finden beim Ziel „${goal?.title}“, nicht unter To-dos.`;
  }
  if (goalId && task.goal_id !== goalId) {
    return `${text} Jetzt ${goal ? `beim Ziel „${goal.title}“` : "ein To-do ohne Ziel"}.`;
  }
  return text;
}

function buildTaskForm(route, task) {
  const isNewStep = route.page === "new-step";
  const values = task ?? { goal_id: route.goalId ?? null, show_in_todos: !isNewStep };
  const element = buildForm("task-form", values, "Der letzte Tag, an dem es erledigt sein soll.");
  // The heading already names the goal of a new step.
  element.querySelector("[data-section=goal]").hidden = isNewStep;
  element.querySelector("[data-submit]").textContent = isNewStep ? "Schritt speichern" : "To-do speichern";
  if (!isNewStep) element.querySelector("[data-more]").remove();

  const save = (body) =>
    task
      ? request(`api/tasks/${task.id}`, "PATCH", body)
      : request("api/tasks", "POST", body);
  connectForm(element, route.parent, save, (saved, submitter) => {
    if (submitter?.matches("[data-more]")) {
      form = null;
      shownHash = null;
      notice.textContent = `„${saved.title}“ gespeichert. Nächster Schritt:`;
    } else {
      leaveTo(route.parent, savedText(saved, route));
    }
  });
  return element;
}

function buildGoalForm(route, goal) {
  const element = buildForm(
    "goal-form",
    goal ?? { show_in_todos: false },
    "Zieldatum: der letzte Tag, an dem das Ziel erreicht sein soll.",
  );
  // New goals are always active.
  if (!goal) element.querySelector("[data-section=status]").remove();
  const save = (body) =>
    goal
      ? request(`api/goals/${goal.id}`, "PATCH", body)
      : request("api/goals", "POST", body);
  connectForm(element, route.parent, save, (saved) =>
    leaveTo(goalHash(saved), `Ziel „${saved.title}“ gespeichert.`),
  );
  return element;
}

/** Keep everything up to date that depends on the field values or the loaded data. */
function updateForm() {
  const { element, task } = form;
  const { title, goal_id: goalField, scheduled_date: date, scheduled_time: time } = element.elements;
  time.disabled = !date.value;
  if (time.disabled) time.value = "";

  let problem = title.value && !title.value.trim() ? "Bitte einen Titel eingeben." : "";
  if (goalField) {
    const goal = findGoal(goalField.value);
    // A task without a goal is always a to-do; there is nothing to choose.
    element.querySelector("[data-section=visibility]").hidden = !goal;
    element.elements.show_in_todos.disabled = !goal;
    byId("form-context").replaceChildren(
      ...(goal
        ? ["Schritt im Ziel ", create("strong", {}, goal.title)]
        : ["Einzelnes To-do ohne Ziel"]),
    );
    const duplicate = findDuplicate(tasks, title.value, goal?.id ?? null, task);
    if (duplicate) problem = duplicateText(duplicate, goal);
    showDuplicate(element, duplicate, problem);
  }
  // Blocks submitting and shows the reason at the field.
  title.setCustomValidity(problem);
}

function showDuplicate(element, duplicate, text) {
  element.elements.title.ariaInvalid = duplicate ? "true" : null;
  const hint = element.querySelector(".duplicate-hint");
  const shown = duplicate ? text : "";
  // Unchanged text must not be announced again.
  if (hint.dataset.text === shown) return;
  hint.dataset.text = shown;
  hint.replaceChildren();
  if (duplicate) {
    const hash = duplicate.goal_id
      ? `#/goals/${duplicate.goal_id}/steps/${duplicate.id}/edit`
      : `#/tasks/${duplicate.id}/edit`;
    hint.append(text, " ", link("Vorhandenen Eintrag bearbeiten", hash));
  }
}

function renderFormPage(route, task, goal) {
  if (form?.hash !== location.hash) {
    const isGoalForm = route.page === "new-goal" || route.page === "edit-goal";
    const element = isGoalForm ? buildGoalForm(route, goal) : buildTaskForm(route, task);
    form = { hash: location.hash, element, task };
    byId("form-slot").replaceChildren(element);
    byId("form-context").textContent = goal
      ? `Ziel „${goal.title}“`
      : "Schritte könnt ihr nach dem Speichern hinzufügen.";
  }
  byId("form-page").querySelector("h1").textContent = pageHeading(route, goal);
  updateForm();
}

/* Rendering */

function renderBreadcrumb(route, goal) {
  const path = breadcrumb(route, goal);
  byId("breadcrumb").hidden = path.length === 0;
  byId("breadcrumb").firstElementChild.replaceChildren(
    ...path.map(([text, hash]) =>
      create("li", {}, hash ? link(text, hash) : create("span", { ariaCurrent: "page" }, text)),
    ),
  );
}

function render() {
  if (!loaded) return;
  const route = parseRoute(location.hash);
  const goal = findGoal(route.goalId);
  const task = findTask(route.taskId);
  if ((route.goalId && !goal) || (route.taskId && !task)) {
    // Deleted, or an outdated link.
    leaveTo(goal || route.section === "todos" ? route.parent : "#/goals", "Diesen Eintrag gibt es nicht mehr.");
    render();
    return;
  }

  const isNewPage = shownHash !== location.hash;
  const focusedKey = document.activeElement?.dataset.key;
  const page = { todos: "todos-page", goals: "goals-page", goal: "goal-page" }[route.page] ?? "form-page";
  for (const id of ["todos-page", "goals-page", "goal-page", "form-page"]) {
    byId(id).hidden = id !== page;
  }
  byId("nav-todos").ariaCurrent = route.section === "todos" ? "true" : null;
  byId("nav-goals").ariaCurrent = route.section === "goals" ? "true" : null;
  document.title = `${pageHeading(route, goal)} – Home Life`;
  renderBreadcrumb(route, goal);

  if (page === "form-page") {
    renderFormPage(route, task, goal);
  } else {
    form = null;
    byId("form-slot").replaceChildren();
    if (page === "todos-page") renderTodosPage();
    else if (page === "goals-page") renderGoalsPage();
    else renderGoalPage(goal);
  }

  const heading = byId(page).querySelector("h1");
  if (isNewPage) {
    errorMessage.hidden = true;
    const isInitial = shownHash === null && page !== "form-page";
    shownHash = location.hash;
    window.scrollTo(0, 0);
    if (route.page.startsWith("new-")) form.element.elements.title.focus();
    else if (!isInitial) heading.focus();
  } else if (focusedKey && !document.activeElement?.dataset.key) {
    const controls = [...byId(page).querySelectorAll("[data-key]")];
    (controls.find((control) => control.dataset.key === focusedKey) ?? heading).focus();
  }
}

/* Start */

function start() {
  window.addEventListener("hashchange", () => {
    // Already on screen if the app itself navigated and rendered.
    if (shownHash === location.hash) return;
    notice.textContent = "";
    render();
    run(async () => {});
  });

  // "Noch X Tage" must be right when a page that stayed open is looked at the next day.
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) render();
  });

  run(async () => {});
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", start, { once: true });
} else {
  start();
}
