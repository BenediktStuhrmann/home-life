/* What the UI shows, without touching the page or the network. */

/** Whole days from one ISO date to another. UTC days always have 24 hours. */
const daysBetween = (from, to) => (Date.parse(to) - Date.parse(from)) / 86_400_000;

/** The local calendar day as an ISO date. */
export function isoToday(now = new Date()) {
  const pad = (number) => String(number).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** How far away a deadline is. */
export function relativeDeadline(dueDate, today = isoToday()) {
  const days = daysBetween(today, dueDate);
  const count = `${Math.abs(days)} ${Math.abs(days) === 1 ? "Tag" : "Tage"}`;
  if (days === 0) return "Heute fällig";
  if (days > 0) return `Noch ${count}`;
  return `Überfällig seit ${days === -1 ? count : `${-days} Tagen`}`;
}

const formatDate = (isoDate) => isoDate.split("-").reverse().join(".");

export function deadlineText(dueDate, finished, today = isoToday()) {
  const text = `Fällig bis ${formatDate(dueDate)}`;
  return finished ? text : `${text} · ${relativeDeadline(dueDate, today)}`;
}

/* A planned date is "2027-01-31" or, with a time, "2027-01-31T18:30". */

export function splitSchedule(scheduledAt) {
  const [date, time = ""] = (scheduledAt ?? "").split("T");
  return { date, time };
}

export function joinSchedule(date, time) {
  if (!date) return null;
  return time ? `${date}T${time}` : date;
}

export function scheduleText(scheduledAt) {
  const { date, time } = splitSchedule(scheduledAt);
  return `Termin am ${formatDate(date)}${time ? `, ${time} Uhr` : ""}`;
}

/**
 * The global to-dos: tasks and goals that are marked for it, as {task} or {goal}.
 * Open entries come oldest first, completed ones most recent first.
 */
export function todoEntries(tasks, goals) {
  const entries = [
    ...tasks.filter((task) => task.show_in_todos).map((task) => ({ task })),
    ...goals
      .filter((goal) => goal.show_in_todos && goal.status !== "archived")
      .map((goal) => ({ goal })),
  ];
  const time = (entry, field) => Date.parse((entry.task ?? entry.goal)[field]);
  const isDone = ({ task, goal }) => (task ? task.completed : goal.status === "completed");
  return {
    open: entries
      .filter((entry) => !isDone(entry))
      .sort((a, b) => time(a, "created_at") - time(b, "created_at")),
    completed: entries
      .filter(isDone)
      .sort((a, b) => time(b, "completed_at") - time(a, "completed_at")),
  };
}

/** The steps of one goal, in the same form as todoEntries(). */
export function stepEntries(tasks, goalId) {
  const steps = tasks.filter((task) => task.goal_id === goalId).map((task) => ({ task }));
  return {
    open: steps.filter(({ task }) => !task.completed),
    completed: steps.filter(({ task }) => task.completed),
  };
}

export function progressText({ task_count: total, completed_task_count: done, progress_percent: percent }) {
  if (!total) return `${percent} % · keine Schritte`;
  return `${percent} % · ${done} von ${total} ${total === 1 ? "Schritt" : "Schritten"} erledigt`;
}

/**
 * The page for a location hash. `parent` is where saving and cancelling lead. The same
 * step can be edited from the to-dos and from its goal, and returns there.
 */
export function parseRoute(hash) {
  const [, section, id, part, stepId, action] = hash.split("/");
  if (section !== "goals") {
    const parent = "#/tasks";
    if (id === "new") return { page: "new-todo", section: "todos", parent };
    if (id && part === "edit") return { page: "edit-todo", section: "todos", taskId: id, parent };
    return { page: "todos", section: "todos" };
  }
  if (!id) return { page: "goals", section };
  if (id === "new") return { page: "new-goal", section, parent: "#/goals" };
  const inGoal = { section, goalId: id, parent: `#/goals/${id}` };
  if (part === "edit") return { ...inGoal, page: "edit-goal" };
  if (part === "steps" && stepId === "new") return { ...inGoal, page: "new-step" };
  if (part === "steps" && action === "edit") {
    return { ...inGoal, page: "edit-todo", taskId: stepId };
  }
  return { ...inGoal, page: "goal", parent: "#/goals" };
}

/** The heading of a page. Forms always say what they create or change. */
export function pageHeading({ page }, goal) {
  switch (page) {
    case "new-todo": return "Neues To-do";
    case "edit-todo": return "To-do bearbeiten";
    case "goals": return "Ziele";
    case "new-goal": return "Neues Ziel";
    case "goal": return goal.title;
    case "edit-goal": return "Ziel bearbeiten";
    case "new-step": return `Schritt zu „${goal.title}“ hinzufügen`;
    default: return "To-dos";
  }
}

/** The path to a page below the two main pages, as [text, hash]; the last is the page. */
export function breadcrumb(route, goal) {
  const { page, section, goalId } = route;
  if (page === "todos" || page === "goals") return [];
  const path = [section === "todos" ? ["To-dos", "#/tasks"] : ["Ziele", "#/goals"]];
  if (goalId && page !== "goal") path.push([goal.title, `#/goals/${goalId}`]);
  path.push([page === "new-step" ? "Schritt hinzufügen" : pageHeading(route, goal), null]);
  return path;
}

/* Duplicates: same title in the same scope. The server has the final say. */

// Upper-casing first treats "ß" like "ss", as the server does.
const normalize = (title) =>
  title.trim().replace(/\s+/g, " ").toUpperCase().toLowerCase();

/** The other task that prevents `title` in this scope; `ownTask` is the one being edited. */
export function findDuplicate(tasks, title, goalId, ownTask) {
  const isSame = (task) =>
    task.goal_id === goalId && normalize(task.title) === normalize(title);
  // Duplicates from before this rule existed can still be edited.
  if (ownTask && isSame(ownTask)) return undefined;
  return tasks.find((task) => task.id !== ownTask?.id && isSame(task));
}

export function duplicateText({ title, completed }, goal) {
  const scope = goal ? `im Ziel „${goal.title}“` : "unter den To-dos ohne Ziel";
  return `„${title}“ gibt es ${scope} bereits${completed ? " (erledigt)" : ""}. Bitte einen anderen Titel wählen.`;
}
