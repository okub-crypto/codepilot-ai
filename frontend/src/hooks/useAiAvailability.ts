import { useEffect, useState } from "react";

import client from "../api/client";

interface Readiness {
  llm_provider?: string;
  llm_configured?: boolean;
}

export interface AiAvailability {
  /** null while the probe is in flight or if it failed. */
  configured: boolean | null;
  provider: string;
}

/**
 * Asks the API whether an LLM credential is present. The readiness probe is
 * public and never fails when the provider is down, so it is safe to poll once
 * per page load.
 */
export function useAiAvailability(): AiAvailability {
  const [state, setState] = useState<AiAvailability>({ configured: null, provider: "" });

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const { data } = await client.get<Readiness>("/api/v1/readyz");
        if (!cancelled) {
          setState({
            configured: data.llm_configured ?? null,
            provider: data.llm_provider ?? "",
          });
        }
      } catch {
        // A failed probe must not block the chat UI.
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  return state;
}
