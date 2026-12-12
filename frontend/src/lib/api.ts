/**
 * API client for Vouch FastAPI backend.
 */

import { rememberRequestId } from "./client-error";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface ApiOptions {
  method?: string;
  body?: unknown;
  token?: string | null;
}

/**
 * Resolves the auth token at request time (e.g. Privy's getAccessToken, which
 * refreshes expired tokens on demand) so long-lived clients never replay a
 * cached, expired JWT.
 */
type TokenProvider = () => Promise<string | null>;
let tokenProvider: TokenProvider | null = null;

export function setApiTokenProvider(provider: TokenProvider | null) {
  tokenProvider = provider;
}

async function resolveToken(explicit?: string | null): Promise<string | null> {
  if (tokenProvider) {
    try {
      const token = await tokenProvider();
      if (token) return token;
    } catch {
      // Fall through to the explicit token, if any.
    }
  }
  return explicit ?? null;
}

async function apiFetch<T>(endpoint: string, options: ApiOptions = {}): Promise<T> {
  const { method = "GET", body } = options;
  const token = await resolveToken(options.token);

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${endpoint}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  // Kept for a crash report, so a browser failure points at a server request.
  rememberRequestId(res.headers.get("x-request-id"));

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: "Unknown error" }));
    throw new Error(error.detail || `API error: ${res.status}`);
  }

  if (res.status === 204) return undefined as T;
  return res.json();
}

// Auth logic is now handled natively via Privy
export async function syncPrivyUser(handle: string, email: string | null, wallet: string | null, token: string) {
  return apiFetch<{ user_id: string; handle: string }>("/auth/sync", {
    method: "POST",
    token,
    body: { handle, email, wallet_address: wallet },
  });
}

export async function searchUsers(query: string) {
  return apiFetch<{ handle: string; id: string }[]>(`/users/search?q=${encodeURIComponent(query)}`);
}
// ─── Commitments ──────────────────────────────────

export interface User {
  id: string;
  handle: string;
  reputation_score: number;
  current_streak: number;
  ward?: string | null;
  created_at: string;
}

export interface Commitment {
  id: string;
  author_id: string;
  accountable_id?: string | null;
  title: string;
  description: string | null;
  measurable_condition: string;
  deadline: string;
  status: string;
  content_hash: string;
  created_at: string;
  resolved_at: string | null;
  voting_ends_at?: string | null;
  appeal_count?: number;
  appeal_reason?: string | null;
  onchain_tx_hash: string | null;
  is_public: boolean;
  jury_pool_size: number | null;

  author?: User;
  juror_count: number;
  evidence_count: number;

  // India PRD §3/§4/§5
  category: "personal" | "civic" | "vendor";
  official_name?: string | null;
  official_role?: string | null;
  ward?: string | null;
  source_type?: "crowd" | "sourced" | null;
  source_citation?: string | null;
  vote_count?: number;
  voided_vote_count?: number;
}

export async function createCommitment(
  data: {
    title: string;
    description?: string;
    measurable_condition: string;
    deadline: string;
    juror_handles: string[];
    category?: "personal" | "civic" | "vendor";
    official_name?: string;
    official_role?: string;
    ward?: string;
    source_type?: "crowd" | "sourced";
    source_citation?: string;
    is_public?: boolean;
    jury_pool_size?: number;
  },
  token: string
) {
  return apiFetch<Commitment>("/commitments", {
    method: "POST",
    body: data,
    token,
  });
}

export async function getCommitment(id: string) {
  return apiFetch<Commitment>(`/commitments/${id}`);
}

export async function updateCommitment(
  id: string,
  data: {
    title?: string;
    description?: string | null;
    measurable_condition?: string;
    deadline?: string;
  },
  token: string
) {
  return apiFetch<Commitment>(`/commitments/${id}`, {
    method: "PATCH",
    body: data,
    token,
  });
}

export async function deleteCommitment(id: string, token: string) {
  return apiFetch<{ deleted: boolean; id: string }>(`/commitments/${id}`, {
    method: "DELETE",
    token,
  });
}

export async function appealCommitment(
  id: string,
  reason: string,
  token: string
) {
  return apiFetch<Commitment>(`/commitments/${id}/appeal`, {
    method: "POST",
    body: { reason },
    token,
  });
}

export async function listCommitments(params?: {
  author?: string;
  status?: string;
  category?: string;
  ward?: string;
  q?: string;
  public_only?: boolean;
  limit?: number;
}) {
  const searchParams = new URLSearchParams();
  if (params?.author) searchParams.set("author", params.author);
  if (params?.status) searchParams.set("status", params.status);
  if (params?.category) searchParams.set("category", params.category);
  if (params?.ward) searchParams.set("ward", params.ward);
  if (params?.q) searchParams.set("q", params.q);
  if (params?.public_only) searchParams.set("public", "true");
  if (params?.limit) searchParams.set("limit", String(params.limit));
  const query = searchParams.toString();
  return apiFetch<{ commitments: Commitment[]; total: number }>(
    `/commitments${query ? `?${query}` : ""}`
  );
}

// ─── Sources / moderation ─────────────────────────

export interface ExtractedCommitment {
  id: string;
  source_id: string;
  subject_name: string;
  statement: string;
  reformulated_condition: string;
  suggested_deadline: string | null;
  confidence: number;
  status: string;
  commitment_id: string | null;
}

export interface SourceDocument {
  id: string;
  title: string;
  source_type: string;
  source_url: string | null;
  content: string;
  published_at: string | null;
  status: string;
  created_at: string;
  reviewed_at: string | null;
  extractions: ExtractedCommitment[];
}

export interface SourceList {
  sources: SourceDocument[];
  total: number;
}

export interface ContradictionFlag {
  id: string;
  source_id: string;
  extracted_commitment_id: string;
  existing_commitment_id: string;
  explanation: string;
  confidence: number;
  status: string;
  created_at: string;
}

export interface ReportItem {
  id: string;
  reason: string;
  status: string;
  created_at: string;
  reporter_handle: string;
  commitment_id: string;
  commitment_title: string;
  /** Bridging flags and quorum collapses are system queue entries. */
  kind?: "report" | "user" | "bridging" | "quorum_lost";
}

export async function listSources(status?: string) {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch<SourceList>(`/sources${qs}`);
}

export async function extractSource(sourceId: string, token: string) {
  return apiFetch<SourceDocument>(`/sources/${sourceId}/extract`, {
    method: "POST",
    token,
  });
}

export async function reviewSource(
  sourceId: string,
  decision: "approved" | "rejected",
  token: string
) {
  return apiFetch<SourceDocument>(`/sources/${sourceId}/review`, {
    method: "POST",
    body: { decision },
    token,
  });
}

export async function reviewExtraction(
  sourceId: string,
  extractionId: string,
  decision: "approved" | "rejected",
  token: string
) {
  return apiFetch<ExtractedCommitment>(
    `/sources/${sourceId}/extractions/${extractionId}/review`,
    { method: "POST", body: { decision }, token }
  );
}

export async function listContradictions(status?: string) {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch<ContradictionFlag[]>(`/contradictions${qs}`);
}

export async function reviewContradiction(
  flagId: string,
  decision: "confirmed" | "dismissed",
  token: string
) {
  return apiFetch<ContradictionFlag>(`/contradictions/${flagId}/review`, {
    method: "POST",
    body: { decision },
    token,
  });
}

export async function listReports(token: string) {
  return apiFetch<ReportItem[]>("/reports", { token });
}

export interface BridgingMetrics {
  civic_verdicts: number;
  bridging_applied: number;
  bridging_applied_pct: number;
  average_ballots_per_juror: number;
  eligible_jurors_by_ward: { ward: string; eligible_jurors: number }[];
}

export async function getBridgingMetrics(token: string) {
  return apiFetch<BridgingMetrics>("/admin/bridging-metrics", { token });
}

export async function resolveBridgingFlag(
  flagId: string,
  action: "clear" | "confirm_sybil" | "suspend_accounts",
  token: string
) {
  return apiFetch<{ id: string; status: string; verdict?: string }>(
    `/admin/bridging-flags/${flagId}/resolve`,
    { method: "POST", body: { action }, token }
  );
}

export interface WaitingCommitment {
  id: string;
  title: string;
  category: string;
  waiting_since: string | null;
  days_waiting: number;
  can_resolve: boolean;
}

export async function listWaitingCommitments(token: string) {
  return apiFetch<WaitingCommitment[]>("/admin/commitments/waiting", { token });
}

export async function resolveWaitingCommitment(commitmentId: string, token: string) {
  return apiFetch<{ id: string; status: string; reason: string }>(
    `/admin/commitments/${commitmentId}/resolve-waiting`,
    { method: "POST", token }
  );
}

export async function resolveReport(
  reportId: string,
  decision: "reviewed" | "dismissed" | "action_taken",
  token: string
) {
  return apiFetch<{ id: string; status: string }>(`/reports/${reportId}/resolve`, {
    method: "POST",
    body: { decision },
    token,
  });
}

// ─── DAO proposals ────────────────────────────────

export interface DaoProposal {
  id: string;
  dao_name: string;
  external_id: string;
  title: string;
  description: string | null;
  url: string | null;
  proposer: string | null;
  status: string;
  source_document_id: string | null;
  created_at: string;
}

export interface DaoProposalList {
  proposals: DaoProposal[];
  total: number;
}

export async function listDaoProposals(status?: string) {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch<DaoProposalList>(`/dao/proposals${qs}`);
}

export async function importDaoProposal(
  data: {
    dao_name: string;
    external_id: string;
    title: string;
    description?: string;
    url?: string;
    proposer?: string;
  },
  token: string
) {
  return apiFetch<DaoProposal>("/dao/proposals", {
    method: "POST",
    body: data,
    token,
  });
}

export async function daoProposalToSource(proposalId: string, token: string) {
  return apiFetch<SourceDocument>(`/dao/proposals/${proposalId}/to-source`, {
    method: "POST",
    token,
  });
}

// ─── Milestones ───────────────────────────────────

export interface Milestone {
  id: string;
  commitment_id: string;
  title: string;
  detail: string | null;
  position: number;
  progress_weight: number;
  target_date: string | null;
  status: string;
  verified_at: string | null;
}

export interface MilestoneList {
  milestones: Milestone[];
  progress: number;
  verified_count: number;
  total_count: number;
}

export async function listMilestones(commitmentId: string) {
  return apiFetch<MilestoneList>(`/commitments/${commitmentId}/milestones`);
}

export async function createMilestone(
  commitmentId: string,
  data: { title: string; detail?: string; target_date?: string | null },
  token: string
) {
  return apiFetch<MilestoneList>(`/commitments/${commitmentId}/milestones`, {
    method: "POST",
    body: data,
    token,
  });
}

export async function submitMilestone(
  commitmentId: string,
  milestoneId: string,
  token: string
) {
  return apiFetch<Milestone>(
    `/commitments/${commitmentId}/milestones/${milestoneId}/submit`,
    { method: "POST", token }
  );
}

export async function verifyMilestone(
  commitmentId: string,
  milestoneId: string,
  decision: "verified" | "pending",
  token: string
) {
  return apiFetch<Milestone>(
    `/commitments/${commitmentId}/milestones/${milestoneId}/verify`,
    { method: "POST", body: { decision }, token }
  );
}

// ─── Saved ────────────────────────────────────────

export async function listSaved(token: string) {
  return apiFetch<Commitment[]>("/saved", { token });
}

export async function getSavedStatus(commitmentId: string, token: string) {
  return apiFetch<{ saved: boolean }>(`/saved/${commitmentId}`, { token });
}

export async function saveCommitment(commitmentId: string, token: string) {
  return apiFetch<{ saved: boolean }>(`/saved/${commitmentId}`, {
    method: "POST",
    token,
  });
}

export async function unsaveCommitment(commitmentId: string, token: string) {
  return apiFetch<{ saved: boolean }>(`/saved/${commitmentId}`, {
    method: "DELETE",
    token,
  });
}

// ─── Evidence ─────────────────────────────────────

export interface Evidence {
  id: string;
  commitment_id: string;
  submitter_id: string;
  type: string;
  content: string;
  content_hash: string;
  /** Lifecycle tag for image evidence: 'before' | 'after' | null. */
  phase?: string | null;
  submitted_at: string;
  submitter?: User;
}

export async function submitEvidence(
  commitmentId: string,
  data: { type: string; content: string; phase?: string | null },
  token: string
) {
  return apiFetch<Evidence>(`/commitments/${commitmentId}/evidence`, {
    method: "POST",
    body: data,
    token,
  });
}

// ─── Votes ────────────────────────────────────────

export interface Vote {
  id: string;
  commitment_id: string;
  juror_id: string;
  vote: string;
  reason: string | null;
  voted_at: string;
  juror?: User;
}

export async function castVote(
  commitmentId: string,
  data: { vote: string; reason?: string },
  token: string
) {
  return apiFetch<Vote>(`/commitments/${commitmentId}/vote`, {
    method: "POST",
    body: data,
    token,
  });
}

export async function getVotes(commitmentId: string) {
  return apiFetch<Vote[]>(`/commitments/${commitmentId}/votes`);
}

// ─── Users ────────────────────────────────────────
export interface ActivityVote {
  id: string;
  commitment_id: string;
  commitment_title: string;
  vote: string;
  reason: string | null;
  voted_at: string;
}

export interface ActivityEvidence {
  id: string;
  commitment_id: string;
  commitment_title: string;
  type: string;
  content: string;
  submitted_at: string;
}

export interface ActivityReputation {
  id: string;
  delta: number;
  reason: string;
  commitment_id: string | null;
  created_at: string;
}

export interface UserActivity {
  votes: ActivityVote[];
  evidence: ActivityEvidence[];
  reputation: ActivityReputation[];
}

export async function getUserActivity(handle: string) {
  return apiFetch<UserActivity>(`/users/${encodeURIComponent(handle)}/activity`);
}

export interface UserProfile {
  user: {
    id: string;
    handle: string;
    reputation_score: number;
    current_streak: number;
    ward?: string | null;
    phone_number_masked?: string | null;
    whatsapp_opted_in?: boolean;
    whatsapp_opt_in_at?: string | null;
    created_at: string;
  };
  stats: {
    commitments_total: number;
    commitments_met: number;
    completion_rate: number;
    jury_accuracy: number;
    total_votes_cast: number;
    partner_count: number;
    /** Evidence submissions by this user, across all commitments. */
    evidence_submitted: number;
    /** Commitments this user has authored (any status). */
    commitments_authored: number;
  };
}

export interface ReputationEvent {
  id: string;
  user_id: string;
  delta: number;
  reason: string;
  commitment_id: string | null;
  created_at: string;
}

export async function getUserProfile(handle: string) {
  return apiFetch<UserProfile>(`/users/${handle}`);
}

export interface PartnerRecord {
  user_id: string;
  handle: string;
  reputation_score: number;
  shared_commitments: number;
  kept_count: number;
  broken_count: number;
  last_shared_at: string | null;
}

export async function getUserPartners(handle: string) {
  return apiFetch<PartnerRecord[]>(`/users/${handle}/partners`);
}

// ─── Area activity (Active in Your Area) ─────────

export interface AreaPin {
  id: string;
  category: "civic" | "vendor" | "personal";
  title: string;
  ward: string | null;
  status: string;
  lat: number;
  lng: number;
}

export interface AreaActivity {
  area: {
    ward: string | null;
    pincodes: string[];
    center: { lat: number | null; lng: number | null };
    radius_km: number;
  };
  civic_count: number;
  vendor_count: number;
  in_verification_count: number;
  in_verification_civic: number;
  in_verification_vendor: number;
  pins: AreaPin[];
}

export async function getAreaActivity(
  params: { ward?: string; pincode?: string; lat?: number; lng?: number; radius_km?: number; scale_km?: number }
) {
  const searchParams = new URLSearchParams();
  if (params.ward) searchParams.set("ward", params.ward);
  if (params.pincode) searchParams.set("pincode", params.pincode);
  if (params.lat !== undefined && params.lng !== undefined) {
    searchParams.set("lat", String(params.lat));
    searchParams.set("lng", String(params.lng));
  }
  if (params.radius_km) searchParams.set("radius_km", String(params.radius_km));
  if (params.scale_km) searchParams.set("scale_km", String(params.scale_km));
  const query = searchParams.toString();
  return apiFetch<AreaActivity>(`/area/activity${query ? `?${query}` : ""}`);
}

export async function getUserCommitments(handle: string) {
  return apiFetch<Commitment[]>(`/users/${handle}/commitments`);
}

export async function getReputationHistory(handle: string) {
  return apiFetch<{ events: ReputationEvent[]; current_score: number }>(
    `/users/${handle}/reputation-history`
  );
}

// ─── Notifications ────────────────────────────────

export interface Notification {
  id: string;
  type: string;
  message: string;
  is_read: boolean;
  link?: string | null;
  created_at: string;
}

export async function getUnreadNotifications(token?: string | null) {
  return apiFetch<Notification[]>("/notifications", { token });
}

export async function markNotificationAsRead(id: string, token?: string | null) {
  return apiFetch<{ status: string }>(`/notifications/${id}/read`, {
    method: "POST",
    token,
  });
}

// ─── Bridging (cross-cluster civic verdicts) ─────

export interface BridgingCluster {
  cluster_id: number;
  juror_ids: string[];
  size: number;
  met: number;
  broken: number;
  abstain: number;
  choice: "met" | "broken" | "split";
}

export interface BridgingResult {
  id: string;
  commitment_id: string;
  verdict: string;
  applied: boolean;
  cluster_count: number;
  winning_clusters: number;
  reason: string | null;
  bridging_flagged: boolean;
  clusters: BridgingCluster[];
  created_at: string;
}

export interface BridgingData {
  commitment_id: string;
  category: string;
  latest: BridgingResult | null;
  history: BridgingResult[];
}

export async function getBridging(commitmentId: string) {
  return apiFetch<BridgingData>(`/commitments/${commitmentId}/bridging`);
}

// ─── Verdict history (Stage 2) ───────────────────

export interface VerdictSnapshot {
  id: string;
  met: number;
  broken: number;
  abstain: number;
  jurors: number;
  event_label: string | null;
  event_type: string;
  created_at: string;
}

export interface VerdictHistoryData {
  commitment_id: string;
  juror_count: number;
  snapshots: VerdictSnapshot[];
}

export async function getVerdictHistory(commitmentId: string) {
  return apiFetch<VerdictHistoryData>(`/commitments/${commitmentId}/verdict-history`);
}

// ─── Evidence (List) ──────────────────────────────

export async function listEvidence(commitmentId: string) {
  return apiFetch<Evidence[]>(`/commitments/${commitmentId}/evidence`);
}

// ─── Jury Pool ────────────────────────────────────

export interface JuryPoolInfo {
  pool_size: number;
  target_size: number | null;
  user_has_joined: boolean;
  user_staked_amount: number;
  available_stake: number | null;
  eligible: boolean;
  reason: string | null;
}

export async function getJuryPool(commitmentId: string, token?: string | null) {
  return apiFetch<JuryPoolInfo>(`/commitments/${commitmentId}/jury-pool`, { token });
}

export async function exportAccount(token: string) {
  return apiFetch<Record<string, unknown>>("/users/me/export", { token });
}

export async function deleteAccount(token: string) {
  return apiFetch<void>("/users/me", { method: "DELETE", token });
}

export async function updateMe(
  data: {
    ward?: string | null;
    preferred_channel?: "email" | "whatsapp" | "webhook";
    locale?: "en" | "hi" | "mr";
    phone_number?: string | null;
  },
  token: string
) {
  return apiFetch<User>("/users/me", { method: "PATCH", body: data, token });
}

export async function optInWhatsApp(phoneNumber: string, token: string) {
  return apiFetch<UserProfile["user"]>("/users/me/whatsapp/opt-in", {
    method: "POST",
    body: { phone_number: phoneNumber },
    token,
  });
}

export async function optOutWhatsApp(token: string) {
  return apiFetch<UserProfile["user"]>("/users/me/whatsapp/opt-out", {
    method: "POST",
    token,
  });
}

export async function joinJuryPool(
  commitmentId: string,
  token: string,
  stakeAmount = 0
) {
  return apiFetch<{ status: string; pool_size: number; staked_amount: number }>(
    `/commitments/${commitmentId}/jury-pool`,
    {
      method: "POST",
      body: { stake_amount: stakeAmount },
      token,
    }
  );
}

export interface JuryInvite {
  commitment_id: string;
  invite_status: "pending" | "accepted" | "declined";
  can_vote: boolean;
}

export async function getJuryInvite(commitmentId: string, token: string) {
  return apiFetch<JuryInvite>(`/commitments/${commitmentId}/jury/invite`, { token });
}

export async function respondToJuryInvite(
  commitmentId: string,
  decision: "accepted" | "declined",
  token: string
) {
  return apiFetch<{ invite_status: string }>(
    `/commitments/${commitmentId}/jury/respond`,
    { method: "POST", body: { decision }, token }
  );
}

