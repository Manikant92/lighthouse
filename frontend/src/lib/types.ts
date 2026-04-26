// Mirrors backend Pydantic models in lighthouse/backend/src/lighthouse/models.py
export type StepStatus = "start" | "progress" | "ok" | "warn" | "error";

export interface StepEvent {
  step_id: string;
  title: string;
  detail?: string | null;
  status: StepStatus;
  timestamp: string;
  payload?: Record<string, unknown> | null;
}

export interface LineageNode {
  id: string;
  fqn: string;
  name: string;
  entity_type: string;
  service?: string | null;
  database?: string | null;
  schema?: string | null;
  owner?: string | null;
  tier?: string | null;
  tags: string[];
  suspect: boolean;
  criticality?: "critical" | "important" | "normal" | null;
  is_target: boolean;
  sandbox_url?: string | null;
  depth: number;
}

export interface LineageEdge {
  id: string;
  source: string;
  target: string;
  suspect: boolean;
  label?: string | null;
}

export interface LineageGraph {
  nodes: LineageNode[];
  edges: LineageEdge[];
}

export interface CauseCard {
  rank: number;
  fqn: string;
  name: string;
  hop_distance: number;
  score: number;
  evidence: string;
  explanation: string;
  sandbox_url?: string | null;
}

export interface OwnerNotification {
  owner: string;
  email?: string | null;
  impacted_entities: string[];
  criticality: "critical" | "important" | "normal";
  sandbox_url?: string | null;
}

export interface ImpactItem {
  fqn: string;
  name: string;
  entity_type: string;
  criticality: "critical" | "important" | "normal";
  owner?: string | null;
  tier?: string | null;
  tags: string[];
  sandbox_url?: string | null;
}

export interface BriefingTable {
  rank: number;
  fqn: string;
  name: string;
  score: number;
  owner?: string | null;
  tier?: string | null;
  description?: string | null;
  column_count?: number | null;
  row_count?: number | null;
  test_count: number;
  sandbox_url?: string | null;
}

export interface Citation {
  n: number;
  label: string;
  url: string;
}

export type InvestigationType = "why-change" | "blast-radius" | "onboard";

export type HealKind =
  | "trigger-pipeline"
  | "tag-suspect"
  | "announce-investigation"
  | "mark-dq-rerun";

export interface HealAction {
  id: string;
  kind: HealKind;
  title: string;
  description: string;
  target_label: string;
  target_id: string;
  target_kind: "table" | "column" | "ingestionPipeline" | "testCase";
  risk: "low" | "medium";
  params: Record<string, unknown>;
}

export interface HealResult {
  ok: boolean;
  message: string;
  evidence: Record<string, unknown>;
  sandbox_url?: string | null;
}

export interface InvestigationResult {
  investigation_type: InvestigationType;
  target_fqn: string;
  target_kind: "table" | "database" | "databaseSchema";
  summary: string;
  narrative: string;
  confidence: "high" | "medium" | "low";
  lineage: LineageGraph;
  cause_cards: CauseCard[];
  impact_items: ImpactItem[];
  notifications: OwnerNotification[];
  briefing_tables: BriefingTable[];
  heal_actions: HealAction[];
  citations: Citation[];
  sandbox_url: string;
  generated_at: string;
}

export interface SearchHit {
  fqn: string;
  name: string;
  entity_type: string;
  service?: string | null;
  description?: string | null;
  sandbox_url?: string | null;
}

export interface Scenario {
  id: string;
  type: InvestigationType;
  title: string;
  caption: string;
  entity_fqn: string;
  fixture_path: string;
}

export interface Health {
  ok: boolean;
  om_ok: boolean;
  om_version?: string | null;
  om_error?: string | null;
  openai_present: boolean;
  cache_size: number;
}
