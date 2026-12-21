export interface Source {
  id: string;
  name: string;
  part: number;
  text: string;
  url: string;
  score: number | null;
  ranks?: { keyword?: number; vector?: number };
  eligible?: boolean;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  trace_id?: string;
  origin?: string;
  sources?: Source[];
}

export interface RunDetail {
  trace: {
    id: string;
    route: string;
    created: number;
    ms: number | null;
    events: string[];
    status: string;
  };
  tasks: {
    agent: string;
    ms: number | null;
    status: string;
    result?: {
      reason?: string;
      memory?: { source: string; count: number; ms: number };
      generation?: {
        model?: string;
        outcome?: string;
        ms?: number;
        total_tokens?: number;
        prompt_tokens?: number;
        completion_tokens?: number;
      };
      documents?: string[];
      method?: string;
      citations?: number;
      filtered?: boolean;
    };
  }[];
  calls: { name: string; ms: number; status: string }[];
  messages: ChatMessage[];
}

export interface BackgroundJob {
  id: string;
  created: number;
  prompt: string;
  attempts: number;
  max_attempts: number;
  due: number;
  trace_id: string | null;
  error: string | null;
  status: "queued" | "running" | "done" | "dead";
  history: {
    number: number;
    started: number;
    finished: number | null;
    trace_id: string | null;
    outcome: "running" | "done" | "failed" | "expired" | "timeout" | "cancelled";
  }[];
}
