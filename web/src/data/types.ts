export type DesignStats = {
  wrong_per_1000: number;
  wrong_decision_per_1000: number;
  overpaid_eur_per_1000: number;
  underpaid_eur_per_1000: number;
  wrongful_denials_per_1000: number;
  auto_denials: number;
  fraud_caught: number | null;
  false_fraud_flags_per_1000: number;
  straight_through: number;
  handler_minutes_per_100: number;
  llm_usd_per_100: number;
  duplicate_payments: number;
  injection_claims: number;
  injection_wrong: number;
  pii_in_logs_share: number;
  wrong_rate_by_language: Record<string, number>;
};

export type EvalRun = { model: string; prompt: string; accuracy: Record<string, number>; by_language: Record<string, number>; usd_per_1000_docs: number };
export type Verdict = { baseline: number; candidate: number; diff: number; lo: number; hi: number; regressed: boolean; improved: boolean };
export type Gate = { pass: boolean; regressed: string[]; fields: Record<string, Verdict>; languages: Record<string, Verdict> };

export type Summary = {
  split: "dev" | "heldout";
  seeds: number[];
  summary: { claims: number; minutes_saved_share: number; languages: Record<string, number>; designs: Record<string, DesignStats> };
  evals: { runs: Record<string, EvalRun>; gates: Record<string, Gate> };
  claims: { id: string; text: string; held: boolean; value: number; min?: number; max?: number }[];
};

export type Step = { step: string } & Record<string, string | number | boolean | string[]>;

export type Example = {
  claim_id: string;
  type: "medical_abroad" | "trip_cancellation";
  product: string;
  country: string;
  language: string;
  currency: string;
  trip: [string, string];
  events: string[];
  statement: string;
  documents: { kind: string; language: string; text: string }[];
  decision: {
    outcome: "pay" | "deny" | "request_info";
    route: "auto" | "human" | "manual";
    amount_eur: number;
    flags: string[];
    steps: Step[];
    reads: Record<string, Record<string, unknown>>;
    llm_usd: number;
    calls: number;
  };
  truth: { outcome: string; payable_eur: number; reasons: string[] };
};
