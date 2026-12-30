const byId = (id) => document.getElementById(id);
const form = byId("add-form");
const titleInput = byId("title");
const errorMessage = byId("error");

async function request(path, method = "GET", body) {
  const response = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body && JSON.stringify(body),
  });
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    // Validation errors arrive as a list, all others as a string.
    const reason = Array.isArray(detail) ? detail.map((d) => d.msg).join(", ") : detail;
    throw new Error(reason || `Request failed (${response.status})`);
  }
  return response.status === 204 ? null : response.json();
}

function renderTask(task) {
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.checked = task.completed;
  checkbox.addEventListener("change", () =>
    run(() => request(`api/tasks/${task.id}`, "PATCH", { completed: checkbox.checked })),
  );

  const title = document.createElement("span");
  title.textContent = task.title;

  const label = document.createElement("label");
  label.append(checkbox, title);

  const deleteButton = document.createElement("button");
  deleteButton.type = "button";
  deleteButton.className = "delete";
  deleteButton.textContent = "Delete";
  deleteButton.setAttribute("aria-label", `Delete ${task.title}`);
  deleteButton.addEventListener("click", () =>
    run(() => request(`api/tasks/${task.id}`, "DELETE")),
  );

  const item = document.createElement("li");
  item.append(label, deleteButton);
  return item;
}

async function refresh() {
  const { tasks } = await request("api/tasks");
  const open = tasks.filter((task) => !task.completed);
  const completed = tasks.filter((task) => task.completed);

  byId("open-tasks").replaceChildren(...open.map(renderTask));
  byId("open-count").textContent = open.length;
  byId("open-empty").hidden = open.length > 0;

  byId("completed-tasks").replaceChildren(...completed.map(renderTask));
  byId("completed-count").textContent = completed.length;
  byId("completed-section").hidden = completed.length === 0;
}

/** Run an action, then reload the list; the server state always wins. */
async function run(action) {
  let failure = null;
  try {
    await action();
  } catch (error) {
    failure = error;
  }
  try {
    await refresh();
  } catch (error) {
    failure ??= error;
  }
  errorMessage.textContent = failure ? failure.message : "";
  errorMessage.hidden = !failure;
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    await request("api/tasks", "POST", { title: titleInput.value });
    form.reset();
    titleInput.focus();
  });
});

run(async () => {});
