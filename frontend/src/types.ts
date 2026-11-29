export interface HealthResponse {
  status: string;
  llm_configured: boolean;
  evidence_ledger_enabled: boolean;
  pubmed_search_enabled: boolean;
  voice_configured: boolean;
  execution_workflows_available: boolean;
  execution_requires_human_approval: boolean;
  scientific_execution_enabled: boolean;
}

export interface ResearchCase {
  research_id: string;
  question: string;
  discipline: string | null;
  context: string | null;
  constraints: string[];
  created_at: string;
  model_data_policy: "local_only" | "hybrid_approved" | "cloud_allowed";
  approved_cloud_providers: string[];
}

export interface Conversation {
  conversation_id: string;
  research_id: string | null;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationMessage {
  message_id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  modality: "text" | "voice_transcription";
  created_at: string;
}

export interface ResearchCaseCreate {
  question: string;
  discipline?: string;
  context?: string;
  constraints: string[];
}
