export interface EvaluationFailure {
  question_id: string;
  question: string;
  answer: string;
  error_types: string[];
  reason: string;
  document_ids: string[];
}

export interface EvaluationRun {
  run: string;
  split: "dev" | "test";
  model: string;
  embedding_model: string;
  sample_count: number;
  concurrency: number;
  completed_at: string;
  configuration_sha256: string;
  metrics: Record<string, number | null>;
  failures: EvaluationFailure[];
}

export interface EvaluationDashboard {
  state: "pending" | "ready";
  human_reviewed: boolean;
  runs: EvaluationRun[];
}
