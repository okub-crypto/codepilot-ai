import { useRef, useState } from "react";

import { normalizeError } from "../../api/errors";
import { projectsApi } from "../../api/projects";
import type { ProjectFile } from "../../types/api";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

type Props = {
  projectId: string;
  files: ProjectFile[];
  onFilesChange: (files: ProjectFile[]) => void;
  onError: (message: string) => void;
  onNotice: (message: string) => void;
};

export default function FilesPanel({
  projectId,
  files,
  onFilesChange,
  onError,
  onNotice,
}: Props) {
  const [uploading, setUploading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function handleUpload(selected: FileList | null) {
    if (!selected || selected.length === 0) return;
    setUploading(true);
    try {
      for (const file of Array.from(selected)) {
        await projectsApi.uploadFile(projectId, file);
      }
      onFilesChange(await projectsApi.listFiles(projectId));
      onNotice(`Uploaded ${selected.length} file(s).`);
    } catch (caught) {
      onError(normalizeError(caught).message);
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  async function handleDelete(fileId: string) {
    try {
      await projectsApi.deleteFile(projectId, fileId);
      onFilesChange(files.filter((file) => file.id !== fileId));
    } catch (caught) {
      onError(normalizeError(caught).message);
    }
  }

  return (
    <section aria-label="Project files" className="space-y-4">
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-5">
        <label htmlFor="file-upload" className="block text-sm font-medium text-slate-200">
          Add source files as context
        </label>
        <p className="mt-1 text-xs text-slate-500">
          Text files only. The assistant retrieves the most relevant ones for each question.
        </p>
        <input
          id="file-upload"
          ref={inputRef}
          type="file"
          multiple
          onChange={(event) => void handleUpload(event.target.files)}
          className="mt-3 block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-slate-200 hover:file:bg-slate-700"
        />
        {uploading && (
          <p className="mt-2 text-xs text-cyan-300" role="status">
            Uploading…
          </p>
        )}
      </div>

      {files.length === 0 ? (
        <p className="text-sm text-slate-500">No files yet.</p>
      ) : (
        <ul className="divide-y divide-slate-800 rounded-xl border border-slate-800 bg-slate-900">
          {files.map((file) => (
            <li key={file.id} className="flex items-center justify-between gap-3 px-5 py-3">
              <div className="min-w-0">
                <p className="truncate text-sm text-slate-200">{file.filename}</p>
                <p className="text-xs text-slate-500">
                  {formatBytes(file.size_bytes)}
                  {file.truncated && " · truncated for context"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => void handleDelete(file.id)}
                aria-label={`Delete ${file.filename}`}
                className="rounded px-2 py-1 text-xs text-red-400 hover:bg-red-950/40 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
