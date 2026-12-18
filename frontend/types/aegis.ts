export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: "ADMIN" | "MANAGER" | "ANALYST";
  organization_id: string;
}

export interface HealthInfo {
  status: string;
  app: string;
  version: string;
  mode: "demo" | "local";
  effective_llm_provider: string;
  database: { status: string; dialect: string; pgvector?: boolean };
  redis: { status: string; enabled: boolean };
  llm: { provider: string; status: string; configured_model: string; is_demo?: boolean; hint?: string };
  embeddings: { provider: string; model: string; status: string; is_neural: boolean };
}

export interface DemoScenario {
  key: string;
  title: string;
  description: string;
  objective: string;
}

export interface WorkflowSummary {
  id: string;
  title: string;
  objective: string;
  scenario_key: string | null;
  mode: string;
  provider_used: string;
  model_used: string;
  status: string;
  iteration_count: number;
  retry_count: number;
  model_call_count: number;
  total_tokens_in: number;
  total_tokens_out: number;
  total_inference_ms: number;
  duration_ms: number;
  error_message: string | null;
  final_result: {
    title?: string;
    executive_summary?: string;
    facts?: string[];
    assumptions?: string[];
    recommendations?: string[];
    key_metrics?: Record<string, unknown>;
  };
  created_at: string;
  completed_at: string | null;
}

export interface WorkflowTaskItem {
  id: string;
  task_key: string;
  name: string;
  description: string;
  agent_name: string;
  depends_on: string[];
  allowed_tools: string[];
  node_type: string;
  wave_index: number;
  status: string;
  retries: number;
  duration_ms: number;
  output: {
    decision_summary?: string;
    confidence?: number;
    evidence?: string[];
    tool_calls?: Array<{ tool: string; status: string }>;
  };
  error_message: string | null;
}

export interface GraphNodePayload {
  id: string;
  type: string;
  wave_index: number;
  data: {
    task_key: string;
    label: string;
    description?: string;
    agent_name: string;
    status: string;
    node_type: string;
    duration_ms?: number;
    retries?: number;
    summary?: string;
    evidence?: string[];
    allowed_tools?: string[];
  };
}

export interface GraphEdgePayload {
  id: string;
  source: string;
  target: string;
}

export interface ApprovalItem {
  id: string;
  workflow_id?: string;
  task_key?: string;
  title: string;
  action_type: string;
  status: string;
  risk_level: string;
  business_justification: string;
  supporting_evidence: string[];
  proposed_action: Record<string, unknown>;
  expected_impact: string;
  responsible_agent: string;
  decision_notes: string | null;
  verification: Record<string, unknown> | null;
  created_at: string;
  decided_at: string | null;
  executed_at?: string | null;
}

export interface WorkflowEventItem {
  id: string;
  seq: number;
  event_type: string;
  agent_name: string | null;
  task_key: string | null;
  message: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface ToolExecutionItem {
  id: string;
  agent_name: string;
  tool_name: string;
  status: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  error_message: string | null;
  duration_ms: number;
  executed_at: string;
}

export interface WorkflowDetail {
  workflow: WorkflowSummary;
  tasks: WorkflowTaskItem[];
  graph: { nodes: GraphNodePayload[]; edges: GraphEdgePayload[] };
  agent_executions: Array<{
    id: string;
    agent_name: string;
    status: string;
    decision_summary: string;
    confidence: number;
    duration_ms: number;
    inference_ms: number;
    provider: string;
    model: string;
    started_at: string;
  }>;
  tool_executions: ToolExecutionItem[];
  approvals: ApprovalItem[];
  events: WorkflowEventItem[];
  checkpoints: Array<{
    id: string;
    version: number;
    node_name: string;
    workflow_status: string;
    iteration_count: number;
    created_at: string;
  }>;
}

export interface DashboardMetrics {
  total_workflows: number;
  active_workflows: number;
  waiting_approval_workflows: number;
  completed_workflows: number;
  failed_workflows: number;
  pending_approvals: number;
  workflow_success_rate_pct: number;
  tool_total_calls: number;
  tool_success_rate_pct: number;
  retry_rate_per_workflow: number;
  avg_execution_ms: number;
  inference_stats: {
    total_model_calls: number;
    total_tokens_in: number;
    total_tokens_out: number;
    avg_inference_ms: number;
  };
  agent_utilization: Array<{
    agent_name: string;
    role: string;
    executions: number;
    success_rate_pct: number;
    avg_duration_ms: number;
    total_tokens: number;
  }>;
  tool_breakdown: Array<{
    tool_name: string;
    total: number;
    success: number;
    success_rate_pct: number;
    avg_ms: number;
  }>;
  latest_evaluation: {
    id: string;
    mode: string;
    provider: string;
    model: string;
    total_scenarios: number;
    passed_scenarios: number;
    task_completion_rate: number;
    tool_success_rate: number;
    retry_recovery_rate: number;
    avg_execution_ms: number;
    created_at: string;
  } | null;
}

export interface AgentInfo {
  name: string;
  role: string;
  responsibilities: string;
  authorized_tools: string[];
  current_status: string;
  current_task: string | null;
  total_executions: number;
  success_rate_pct: number;
  avg_duration_ms: number;
  recent_executions: Array<{
    id: string;
    workflow_id: string;
    status: string;
    decision_summary: string;
    confidence: number;
    duration_ms: number;
    provider: string;
    model: string;
    started_at: string;
  }>;
}

export interface EvaluationRunItem {
  id: string;
  mode: string;
  provider: string;
  model: string;
  total_scenarios: number;
  passed_scenarios: number;
  task_completion_rate: number;
  tool_success_rate: number;
  retry_recovery_rate: number;
  avg_execution_ms: number;
  avg_inference_ms: number;
  results: Array<{
    id: string;
    category: string;
    title: string;
    passed: boolean;
    duration_ms: number;
    detail: string;
  }>;
  created_at: string;
}
