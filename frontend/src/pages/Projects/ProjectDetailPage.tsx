import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { normalizeError } from "../../api/errors";
import { projectsApi } from "../../api/projects";
import Sidebar from "../../components/layout/Sidebar";
import TopBar from "../../components/layout/TopBar";
import ContextPanel from "../../components/projects/ContextPanel";
import RunPanel from "../../components/projects/RunPanel";
import FilesPanel from "../../components/projects/FilesPanel";
import TasksPanel from "../../components/projects/TasksPanel";
import Alert from "../../components/ui/Alert";
import type { Project, ProjectFile, ProjectTask } from "../../types/api";

const TABS = ["Files", "Tasks", "Context", "Run"] as const;
type Tab = (typeof TABS)[number];

export default function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const [project, setProject] = useState<Project | null>(null);
  const [files, setFiles] = useState<ProjectFile[]>([]);
  const [tasks, setTasks] = useState<ProjectTask[]>([]);
  const [tab, setTab] = useState<Tab>("Files");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Load everything the page shows. State is only set after the await so the
  // effect never triggers a synchronous render cascade.
  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;

    void (async () => {
      try {
        const [fetchedProject, fetchedFiles, fetchedTasks] = await Promise.all([
          projectsApi.get(projectId),
          projectsApi.listFiles(projectId),
          projectsApi.listTasks(projectId),
        ]);
        if (cancelled) return;
        setProject(fetchedProject);
        setFiles(fetchedFiles);
        setTasks(fetchedTasks);
      } catch (caught) {
        if (!cancelled) setError(normalizeError(caught).message);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [projectId]);

  return (
    <div className="flex min-h-screen bg-slate-950">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar title={project?.name ?? "Project"} />

        <main className="flex-1 space-y-6 p-4 sm:p-8">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <Link
                to="/projects"
                className="text-xs text-slate-400 hover:text-cyan-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                ← All projects
              </Link>
              {project?.description && (
                <p className="mt-1 max-w-2xl text-sm text-slate-400">{project.description}</p>
              )}
              {project && (
                <p className="mt-1 text-xs text-slate-500">
                  {project.language || "any language"} · {files.length} files · {tasks.length}{" "}
                  tasks
                </p>
              )}
            </div>
            <Link
              to="/ai"
              className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
            >
              Chat about this project
            </Link>
          </div>

          {error && <Alert variant="error">{error}</Alert>}
          {notice && <Alert variant="success">{notice}</Alert>}

          <div
            role="tablist"
            aria-label="Project sections"
            className="flex gap-1 border-b border-slate-800"
          >
            {TABS.map((item) => (
              <button
                key={item}
                type="button"
                role="tab"
                aria-selected={tab === item}
                onClick={() => setTab(item)}
                className={`rounded-t-lg px-4 py-2 text-sm font-medium focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                  tab === item
                    ? "border-b-2 border-cyan-400 text-cyan-300"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {item}
              </button>
            ))}
          </div>

          {projectId && tab === "Files" && (
            <FilesPanel
              projectId={projectId}
              files={files}
              onFilesChange={setFiles}
              onError={setError}
              onNotice={setNotice}
            />
          )}
          {projectId && tab === "Tasks" && (
            <TasksPanel
              projectId={projectId}
              tasks={tasks}
              onTasksChange={setTasks}
              onError={setError}
            />
          )}
          {projectId && tab === "Context" && (
            <ContextPanel projectId={projectId} onError={setError} />
          )}
          {projectId && tab === "Run" && (
            <RunPanel projectId={projectId} onError={setError} />
          )}
        </main>
      </div>
    </div>
  );
}
