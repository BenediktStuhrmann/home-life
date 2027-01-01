// Run by test_presentation.py, or directly: node --test tests/presentation.test.mjs
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

// Imported as text, because without a package.json Node does not expect a module in a .js file.
const source = await readFile(
  new URL("../src/home_life/static/presentation.js", import.meta.url),
  "utf8",
);
const {
  breadcrumb,
  deadlineText,
  duplicateText,
  findDuplicate,
  isoToday,
  joinSchedule,
  pageHeading,
  parseRoute,
  progressText,
  relativeDeadline,
  scheduleText,
  splitSchedule,
  stepEntries,
  todoEntries,
} = await import(`data:text/javascript,${encodeURIComponent(source)}`);

test("relative deadline", () => {
  const today = "2026-12-30";
  assert.equal(relativeDeadline("2026-12-30", today), "Heute fällig");
  assert.equal(relativeDeadline("2026-12-31", today), "Noch 1 Tag");
  assert.equal(relativeDeadline("2027-01-02", today), "Noch 3 Tage");
  assert.equal(relativeDeadline("2026-12-29", today), "Überfällig seit 1 Tag");
  assert.equal(relativeDeadline("2026-12-20", today), "Überfällig seit 10 Tagen");
  // Across the start of daylight saving time.
  assert.equal(relativeDeadline("2027-03-29", "2027-03-27"), "Noch 2 Tage");
});

test("finished items have no relative deadline", () => {
  const text = (finished) => deadlineText("2027-01-02", finished, "2026-12-30");
  assert.equal(text(false), "Fällig bis 02.01.2027 · Noch 3 Tage");
  assert.equal(text(true), "Fällig bis 02.01.2027");
});

test("today is the local day", () => {
  assert.equal(isoToday(new Date(2027, 0, 5, 0, 1)), "2027-01-05");
  assert.equal(isoToday(new Date(2027, 0, 5, 23, 59)), "2027-01-05");
});

test("planned date with and without time", () => {
  assert.equal(scheduleText("2027-01-05"), "Termin am 05.01.2027");
  assert.equal(scheduleText("2027-01-05T18:30"), "Termin am 05.01.2027, 18:30 Uhr");
  for (const value of ["2027-01-05", "2027-01-05T18:30", null]) {
    const { date, time } = splitSchedule(value);
    assert.equal(joinSchedule(date, time), value);
  }
});

test("to-dos contain the marked tasks and goals", () => {
  const at = (day) => `2027-01-0${day}T10:00:00Z`;
  const task = (id, day, extra) => ({
    id, created_at: at(day), completed: false, completed_at: null, show_in_todos: true, ...extra,
  });
  const goal = (id, day, extra) => ({
    id, created_at: at(day), status: "active", completed_at: null, show_in_todos: true, ...extra,
  });
  const { open, completed } = todoEntries(
    [
      task("t1", 1),
      task("t3", 3, { goal_id: "g2" }),
      task("hidden", 1, { goal_id: "g2", show_in_todos: false }),
      task("t-done", 1, { completed: true, completed_at: at(5) }),
    ],
    [
      goal("g2", 2),
      goal("unmarked", 2, { show_in_todos: false }),
      goal("archived", 2, { status: "archived" }),
      goal("g-done", 2, { status: "completed", completed_at: at(6) }),
    ],
  );
  const ids = (entries) => entries.map((entry) => (entry.task ?? entry.goal).id);
  assert.deepEqual(ids(open), ["t1", "g2", "t3"]);
  assert.deepEqual(ids(completed), ["g-done", "t-done"]);
});

test("every form has a heading that names what it creates or changes", () => {
  const goal = { title: "Garten" };
  const heading = (hash) => pageHeading(parseRoute(hash), goal);
  assert.equal(heading("#/tasks/new"), "Neues To-do");
  assert.equal(heading("#/tasks/t1/edit"), "To-do bearbeiten");
  assert.equal(heading("#/goals/new"), "Neues Ziel");
  assert.equal(heading("#/goals/g1/edit"), "Ziel bearbeiten");
  assert.equal(heading("#/goals/g1/steps/new"), "Schritt zu „Garten“ hinzufügen");
  assert.equal(heading("#/goals/g1/steps/t1/edit"), "To-do bearbeiten");
});

test("pages", () => {
  for (const hash of ["", "#/tasks", "#/unknown"]) {
    assert.deepEqual(parseRoute(hash), { page: "todos", section: "todos" });
  }
  assert.equal(parseRoute("#/goals").page, "goals");
  assert.equal(parseRoute("#/goals/g1").page, "goal");
});

test("editing a step returns to where it was opened", () => {
  const fromTodos = parseRoute("#/tasks/t1/edit");
  const fromGoal = parseRoute("#/goals/g1/steps/t1/edit");
  assert.deepEqual([fromTodos.taskId, fromTodos.parent], ["t1", "#/tasks"]);
  assert.deepEqual([fromGoal.taskId, fromGoal.parent], ["t1", "#/goals/g1"]);
});

test("breadcrumb of a step leads through its goal", () => {
  const goal = { title: "Garten" };
  const path = (hash) => breadcrumb(parseRoute(hash), goal);
  assert.deepEqual(path("#/goals/g1/steps/t1/edit"), [
    ["Ziele", "#/goals"],
    ["Garten", "#/goals/g1"],
    ["To-do bearbeiten", null],
  ]);
  assert.deepEqual(path("#/goals/g1"), [["Ziele", "#/goals"], ["Garten", null]]);
  assert.deepEqual(path("#/tasks"), []);
});

test("a goal lists all of its steps and nothing else", () => {
  const task = (id, goal_id, completed) => ({ id, goal_id, completed, show_in_todos: false });
  const { open, completed } = stepEntries(
    [task("a", "g1", false), task("b", "g1", true), task("c", "g2", false), task("d", null, false)],
    "g1",
  );
  assert.deepEqual(open.map(({ task }) => task.id), ["a"]);
  assert.deepEqual(completed.map(({ task }) => task.id), ["b"]);
});

test("progress", () => {
  const text = (task_count, completed_task_count, progress_percent) =>
    progressText({ task_count, completed_task_count, progress_percent });
  assert.equal(text(0, 0, 0), "0 % · keine Schritte");
  assert.equal(text(1, 1, 100), "100 % · 1 von 1 Schritt erledigt");
  assert.equal(text(3, 1, 33), "33 % · 1 von 3 Schritten erledigt");
});

test("duplicates exist only within one goal or among the tasks without one", () => {
  const tasks = [
    { id: "a", title: "Große  Straße", goal_id: null, completed: false },
    { id: "b", title: "Rasen mähen", goal_id: "g1", completed: true },
    { id: "c", title: "rasen mähen", goal_id: "g1", completed: false },
  ];
  assert.equal(findDuplicate(tasks, " GROSSE strasse ", null)?.id, "a");
  assert.equal(findDuplicate(tasks, "Große Straße", "g1"), undefined);
  assert.equal(findDuplicate(tasks, "Große Straße", null, tasks[0]), undefined);
  // An old duplicate can keep its title.
  assert.equal(findDuplicate(tasks, "Rasen mähen", "g1", tasks[2]), undefined);

  assert.match(duplicateText(tasks[0], undefined), /unter den To-dos ohne Ziel bereits\./);
  assert.match(duplicateText(tasks[1], { title: "Garten" }), /im Ziel „Garten“ bereits \(erledigt\)/);
});
