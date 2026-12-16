import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { normalizeError } from "../../api/errors";
import { projectsApi } from "../../api/projects";
import Sidebar from "../../components/layout/Sidebar";
import TopBar from "../../components/layout/TopBar";
import Alert from "../../components/ui/Alert";
import Button from "../../components/ui/Button";
import FormField from "../../components/ui/FormField";
import type { Project } from "../../types/api";

const LANGUAGES = [
  "python",
  "typescript",
  "javascript",
  "go",
  "rust",
  "java",
  "csharp",
  "php",
  "ruby",
  "other",
];

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  const [name, setName] = useState("");
  const [language, setLanguage] = useState("python");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);

  async function load(term: string) {
    setLoading(true);
    try {
      setProjects(await projectsApi.list(term || undefined));
      setError(null);
    } catch (caught) {
      setError(normalizeError(caught).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const timer = setTimeout(() => {
      void load(search);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) return;
    setCreating(true);
    try {
      const created = await projectsApi.create({
        name: name.trim(),
        description: description.trim(),
        language,
      });
      setProjects((current) => [created, ...current]);
      setName("");
      setDescription("");
      setError(null);
    } catch (caught) {
      setError(normalizeError(caught).message);
    } finally {
      setCreating(false);
    }
  }

  async function handleDelete(id: string) {
    try {
      await projectsApi.remove(id);
      setProjects((current) => current.filter((project) => project.id !== id));
    } catch (caught) {
      setError(normalizeError(caught).message);
    }
  }

  return (
    <div className="flex min-h-screen bg-slate-950">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar title="Projects" />

        <main className="flex-1 space-y-6 p-4 sm:p-8">
          {error && <Alert variant="error">{error}</Alert>}

          <form
            onSubmit={handleCreate}
            className="grid gap-4 rounded-xl border border-slate-800 bg-slate-900 p-5 sm:grid-cols-2"
          >
            <div className="sm:col-span-2">
              <h2 className="text-lg font-semibold text-white">New project</h2>
              <p className="mt-1 text-sm text-slate-400">
                Group chats, uploaded files and tasks so the assistant has context.
              </p>
            </div>

            <FormField
              label="Project name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Payments API"
              required
            />

            <div className="space-y-2">
              <label htmlFor="project-language" className="block text-sm font-medium text-slate-200">
                Primary language
              </label>
              <select
                id="project-language"
                value={language}
                onChange={(event) => setLanguage(event.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2.5 text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                {LANGUAGES.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </select>
            </div>

            <div className="sm:col-span-2">
              <FormField
                label="Description (optional)"
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="What this project does, and any conventions the AI should follow."
              />
            </div>

            <div className="sm:col-span-2">
              <Button type="submit" loading={creating} disabled={!name.trim()}>
                Create project
              </Button>
            </div>
          </form>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold text-white">Your projects</h2>
            <div className="w-full sm:w-64">
              <label htmlFor="project-search" className="sr-only">
                Search projects
              </label>
              <input
                id="project-search"
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search projects…"
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              />
            </div>
          </div>

          {loading && <p className="text-sm text-slate-500" role="status">Loading…</p>}
          {!loading && projects.length === 0 && (
            <p className="text-sm text-slate-500">No projects yet. Create one above.</p>
          )}

          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((project) => (
              <li
                key={project.id}
                className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900 p-5"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <Link
                      to={`/projects/${project.id}`}
                      className="truncate font-semibold text-white hover:text-cyan-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                    >
                      {project.name}
                    </Link>
                    <span className="shrink-0 rounded-full border border-slate-700 px-2 py-0.5 text-[10px] uppercase tracking-wide text-slate-400">
                      {project.status}
                    </span>
                  </div>
                  {project.description && (
                    <p className="mt-2 line-clamp-2 text-sm text-slate-400">
                      {project.description}
                    </p>
                  )}
                  <p className="mt-3 text-xs text-slate-500">
                    {project.language || "any language"} · {project.file_count} files ·{" "}
                    {project.task_count} tasks
                  </p>
                </div>

                <div className="mt-4 flex items-center gap-2">
                  <Link
                    to={`/projects/${project.id}`}
                    className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                  >
                    Open
                  </Link>
                  <button
                    type="button"
                    onClick={() => void handleDelete(project.id)}
                    className="rounded-lg px-3 py-1.5 text-xs font-medium text-red-400 hover:bg-red-950/40 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
                  >
                    Delete
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </main>
      </div>
    </div>
  );
}
