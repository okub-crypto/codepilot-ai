import client from "./client";
import type {
  ContextPreview,
  Project,
  ProjectFile,
  ProjectFileDetail,
  ProjectTask,
  TaskPriority,
  TaskStatus,
} from "../types/api";

export const projectsApi = {
  async list(search?: string): Promise<Project[]> {
    const { data } = await client.get<Project[]>("/api/v1/projects", {
      params: search ? { search } : undefined,
    });
    return data;
  },

  async create(payload: {
    name: string;
    description?: string;
    language?: string;
    repository_url?: string;
  }): Promise<Project> {
    const { data } = await client.post<Project>("/api/v1/projects", payload);
    return data;
  },

  async get(id: string): Promise<Project> {
    const { data } = await client.get<Project>(`/api/v1/projects/${id}`);
    return data;
  },

  async update(id: string, payload: Partial<Project>): Promise<Project> {
    const { data } = await client.patch<Project>(`/api/v1/projects/${id}`, payload);
    return data;
  },

  async remove(id: string): Promise<void> {
    await client.delete(`/api/v1/projects/${id}`);
  },

  async listFiles(projectId: string): Promise<ProjectFile[]> {
    const { data } = await client.get<ProjectFile[]>(`/api/v1/projects/${projectId}/files`);
    return data;
  },

  async getFile(projectId: string, fileId: string): Promise<ProjectFileDetail> {
    const { data } = await client.get<ProjectFileDetail>(
      `/api/v1/projects/${projectId}/files/${fileId}`,
    );
    return data;
  },

  async uploadFile(projectId: string, file: File): Promise<ProjectFile> {
    const form = new FormData();
    form.append("file", file);
    // Let the browser set the multipart boundary; do not set Content-Type here.
    const { data } = await client.post<ProjectFile>(
      `/api/v1/projects/${projectId}/files`,
      form,
      { headers: { "Content-Type": undefined } },
    );
    return data;
  },

  async deleteFile(projectId: string, fileId: string): Promise<void> {
    await client.delete(`/api/v1/projects/${projectId}/files/${fileId}`);
  },

  async contextPreview(projectId: string, query: string): Promise<ContextPreview> {
    const { data } = await client.get<ContextPreview>(
      `/api/v1/projects/${projectId}/context`,
      { params: { q: query } },
    );
    return data;
  },

  async listTasks(projectId: string): Promise<ProjectTask[]> {
    const { data } = await client.get<ProjectTask[]>(`/api/v1/projects/${projectId}/tasks`);
    return data;
  },

  async createTask(
    projectId: string,
    payload: { title: string; description?: string; priority?: TaskPriority },
  ): Promise<ProjectTask> {
    const { data } = await client.post<ProjectTask>(
      `/api/v1/projects/${projectId}/tasks`,
      payload,
    );
    return data;
  },

  async updateTask(
    projectId: string,
    taskId: string,
    payload: { title?: string; status?: TaskStatus; priority?: TaskPriority },
  ): Promise<ProjectTask> {
    const { data } = await client.patch<ProjectTask>(
      `/api/v1/projects/${projectId}/tasks/${taskId}`,
      payload,
    );
    return data;
  },

  async deleteTask(projectId: string, taskId: string): Promise<void> {
    await client.delete(`/api/v1/projects/${projectId}/tasks/${taskId}`);
  },
};
