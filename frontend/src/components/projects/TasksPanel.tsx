import { useState } from "react";

import { normalizeError } from "../../api/errors";
import { projectsApi } from "../../api/projects";
import Button from "../ui/Button";
import type { ProjectTask, TaskStatus } from "../../types/api";

const COLUMNS: { status: TaskStatus; label: string }[] = [
  { status: "todo", label: "To do" },
  { status: "in_progress", label: "In progress" },
  { status: "done", label: "Done" },
];

type Props = {
  projectId: string;
  tasks: ProjectTask[];
  onTasksChange: (tasks: ProjectTask[]) => void;
  onError: (message: string) => void;
};

export default function TasksPanel({ projectId, tasks, onTasksChange, onError }: Props) {
  const [title, setTitle] = useState("");

  async function addTask() {
    if (!title.trim()) return;
    try {
      const created = await projectsApi.createTask(projectId, { title: title.trim() });
      onTasksChange([...tasks, created]);
      setTitle("");
    } catch (caught) {
      onError(normalizeError(caught).message);
    }
  }

  async function setStatus(task: ProjectTask, status: TaskStatus) {
    try {
      const updated = await projectsApi.updateTask(projectId, task.id, { status });
      onTasksChange(tasks.map((item) => (item.id === task.id ? updated : item)));
    } catch (caught) {
      onError(normalizeError(caught).message);
    }
  }

  async function removeTask(taskId: string) {
    try {
      await projectsApi.deleteTask(projectId, taskId);
      onTasksChange(tasks.filter((item) => item.id !== taskId));
    } catch (caught) {
      onError(normalizeError(caught).message);
    }
  }

  return (
    <section aria-label="Project tasks" className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <label htmlFor="new-task" className="sr-only">
          New task
        </label>
        <input
          id="new-task"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              void addTask();
            }
          }}
          placeholder="Add a task…"
          className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
        />
        <Button onClick={() => void addTask()} disabled={!title.trim()}>
          Add
        </Button>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {COLUMNS.map((column) => {
          const items = tasks.filter((task) => task.status === column.status);
          return (
            <div key={column.status} className="rounded-xl border border-slate-800 bg-slate-900 p-4">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-400">
                {column.label} ({items.length})
              </h3>
              <ul className="space-y-2">
                {items.map((task) => (
                  <li key={task.id} className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                    <p className="text-sm text-slate-200">{task.title}</p>
                    <div className="mt-2 flex items-center gap-2">
                      <label className="sr-only" htmlFor={`status-${task.id}`}>
                        Status for {task.title}
                      </label>
                      <select
                        id={`status-${task.id}`}
                        value={task.status}
                        onChange={(event) =>
                          void setStatus(task, event.target.value as TaskStatus)
                        }
                        className="rounded border border-slate-700 bg-slate-800 px-1 py-0.5 text-xs text-slate-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                      >
                        {COLUMNS.map((option) => (
                          <option key={option.status} value={option.status}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => void removeTask(task.id)}
                        aria-label={`Delete task ${task.title}`}
                        className="rounded px-1 text-xs text-red-400 hover:bg-red-950/40 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
                      >
                        ✕
                      </button>
                    </div>
                  </li>
                ))}
                {items.length === 0 && <li className="text-xs text-slate-600">Nothing here.</li>}
              </ul>
            </div>
          );
        })}
      </div>
    </section>
  );
}
