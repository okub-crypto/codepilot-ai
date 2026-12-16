import client from "./client";
import type { ExecutionRun } from "../types/api";

export interface RunCodePayload {
  language: "python" | "bash";
  files: Record<string, string>;
  command?: string[];
  project_id?: string;
}

export const sandboxApi = {
  async run(payload: RunCodePayload): Promise<ExecutionRun> {
    const { data } = await client.post<ExecutionRun>("/api/v1/sandbox/run", payload, {
      timeout: 120_000,
    });
    return data;
  },

  async runs(limit = 20): Promise<ExecutionRun[]> {
    const { data } = await client.get<ExecutionRun[]>("/api/v1/sandbox/runs", {
      params: { limit },
    });
    return data;
  },
};

export default sandboxApi;
