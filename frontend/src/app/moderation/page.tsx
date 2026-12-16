"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  listSources,
  extractSource,
  reviewSource,
  reviewExtraction,
  listContradictions,
  reviewContradiction,
  listReports,
  resolveReport,
  resolveBridgingFlag,
  getBridgingMetrics,
  listWaitingCommitments,
  resolveWaitingCommitment,
  type SourceDocument,
  type ContradictionFlag,
  type ReportItem,
  type BridgingMetrics,
  type WaitingCommitment,
} from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDate } from "@/lib/utils";
import { AlertTriangle, Clock, FileText, Flag, ShieldCheck } from "lucide-react";

type Tab = "sources" | "contradictions" | "waiting" | "reports";

export default function ModerationPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState<Tab>("sources");
  const [sources, setSources] = useState<SourceDocument[]>([]);
  const [contradictions, setContradictions] = useState<ContradictionFlag[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [waiting, setWaiting] = useState<WaitingCommitment[]>([]);
  const [metrics, setMetrics] = useState<BridgingMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!user) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [sourceData, contradictionData, reportData] = await Promise.all([
        listSources(),
        listContradictions("open"),
        listReports(user.token),
      ]);
      setSources(sourceData.sources);
      setContradictions(contradictionData);
      setReports(reportData.filter((r) => r.status === "pending"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the moderation queue");
    } finally {
      setLoading(false);
    }
    try {
      setMetrics(await getBridgingMetrics(user.token));
    } catch {
      // Non-moderator or metrics unavailable: the queue still loads.
      setMetrics(null);
    }
    try {
      const waitingData = await listWaitingCommitments(user.token);
      setWaiting(Array.isArray(waitingData) ? waitingData : []);
    } catch {
      setWaiting([]);
    }
  }, [user]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const run = async (key: string, action: () => Promise<unknown>) => {
    setBusy(key);
    setError(null);
    try {
      await action();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="shell-content" style={{ paddingBottom: "96px" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "4px" }}>
        <ShieldCheck size={26} style={{ color: "var(--accent-primary)" }} />
        <h1 style={{ fontSize: "var(--font-display)", fontWeight: 700, margin: 0 }}>
          Moderation
        </h1>
      </div>
      <p style={{ color: "var(--text-secondary)", marginBottom: "20px" }}>
        Review sources, AI extractions, contradictions, and user reports. Every
        action is recorded against your moderator account.
      </p>

      {!user ? (
        <div className="card" style={{ padding: "24px", color: "var(--text-secondary)" }}>
          Sign in with a moderator account to review the queue.
        </div>
      ) : (
        <>
          {metrics && (
            <div className="card" style={{ padding: "18px", marginBottom: "18px" }}>
              <div style={{ fontWeight: 600, marginBottom: "10px" }}>Bridging metrics</div>
              <div style={{ display: "flex", gap: "28px", flexWrap: "wrap", fontSize: "var(--font-caption)", color: "var(--text-secondary)" }}>
                <div>
                  Civic verdicts: <strong style={{ color: "var(--text-primary)" }}>{metrics.civic_verdicts}</strong>
                </div>
                <div>
                  Bridging applied: <strong style={{ color: "var(--text-primary)" }}>{metrics.bridging_applied_pct}%</strong>
                  {" "}({metrics.bridging_applied})
                </div>
                <div>
                  Avg ballots per juror: <strong style={{ color: "var(--text-primary)" }}>{metrics.average_ballots_per_juror}</strong>
                </div>
              </div>
              <div style={{ marginTop: "10px", fontSize: "var(--font-caption)", color: "var(--text-secondary)" }}>
                Eligible for clustering per ward:{" "}
                {metrics.eligible_jurors_by_ward.length === 0
                  ? "none"
                  : metrics.eligible_jurors_by_ward
                      .map((w) => `${w.ward}: ${w.eligible_jurors}`)
                      .join(" · ")}
              </div>
            </div>
          )}
          <div className="status-strip" style={{ marginBottom: "20px" }}>
            <button
              className={`status-tab ${tab === "sources" ? "active" : ""}`}
              onClick={() => setTab("sources")}
            >
              Sources ({sources.length})
            </button>
            <button
              className={`status-tab ${tab === "contradictions" ? "active" : ""}`}
              onClick={() => setTab("contradictions")}
            >
              Contradictions ({contradictions.length})
            </button>
            <button
              className={`status-tab ${tab === "waiting" ? "active" : ""}`}
              onClick={() => setTab("waiting")}
            >
              Waiting appeals ({waiting.length})
            </button>
            <button
              className={`status-tab ${tab === "reports" ? "active" : ""}`}
              onClick={() => setTab("reports")}
            >
              Reports ({reports.length})
            </button>
          </div>

          {error && (
            <div className="card" style={{ padding: "16px", marginBottom: "16px", color: "var(--accent-broken)" }}>
              {error}
            </div>
          )}

          {loading ? (
            <div style={{ padding: "40px 0", textAlign: "center", color: "var(--text-secondary)" }}>
              Loading moderation queue...
            </div>
          ) : tab === "sources" ? (
            sources.length === 0 ? (
              <Empty label="No sources in the queue" />
            ) : (
              sources.map((s) => (
                <div key={s.id} className="card" style={{ padding: "18px", marginBottom: "12px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: "12px" }}>
                    <div>
                      <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                        <FileText size={16} style={{ color: "var(--accent-primary)" }} />
                        <strong>{s.title}</strong>
                      </div>
                      <div style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)", marginTop: "4px" }}>
                        {s.source_type} · {s.status} · submitted {formatDate(s.created_at)}
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                      {s.status === "pending" && (
                        <button
                          className="btn btn-outline"
                          disabled={busy === `extract-${s.id}`}
                          onClick={() => run(`extract-${s.id}`, () => extractSource(s.id, user.token))}
                        >
                          {busy === `extract-${s.id}` ? "Extracting..." : "Extract"}
                        </button>
                      )}
                      <button
                        className="btn btn-outline"
                        disabled={busy === `approve-${s.id}`}
                        onClick={() => run(`approve-${s.id}`, () => reviewSource(s.id, "approved", user.token))}
                      >
                        Approve source
                      </button>
                      <button
                        className="btn btn-outline"
                        disabled={busy === `reject-${s.id}`}
                        onClick={() => run(`reject-${s.id}`, () => reviewSource(s.id, "rejected", user.token))}
                      >
                        Reject
                      </button>
                    </div>
                  </div>

                  <p style={{ color: "var(--text-secondary)", margin: "10px 0 6px" }}>
                    {s.content.slice(0, 400)}
                    {s.content.length > 400 ? "…" : ""}
                  </p>
                  {s.source_url && (
                    <a href={s.source_url} target="_blank" rel="noreferrer" style={{ color: "var(--accent-primary)", fontSize: "var(--font-caption)" }}>
                      Open original source
                    </a>
                  )}

                  {s.extractions.length > 0 && (
                    <div style={{ marginTop: "14px", borderTop: "1px solid var(--border-subtle)", paddingTop: "10px" }}>
                      <div style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)", marginBottom: "8px" }}>
                        Extracted promises
                      </div>
                      {s.extractions.map((e) => (
                        <div key={e.id} style={{ marginBottom: "10px" }}>
                          <div style={{ fontWeight: 600 }}>{e.statement}</div>
                          <div style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)" }}>
                            @{e.subject_name} · {Math.round(e.confidence * 100)}% confidence
                          </div>
                          <div style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)", margin: "4px 0" }}>
                            Condition: {e.reformulated_condition}
                          </div>
                          {e.status === "pending" ? (
                            <div style={{ display: "flex", gap: "6px" }}>
                              <button
                                className="btn btn-primary"
                                style={{ fontSize: "var(--font-caption)", padding: "5px 10px" }}
                                disabled={busy === `ext-approve-${e.id}`}
                                onClick={() =>
                                  run(`ext-approve-${e.id}`, () =>
                                    reviewExtraction(s.id, e.id, "approved", user.token)
                                  )
                                }
                              >
                                Publish commitment
                              </button>
                              <button
                                className="btn btn-outline"
                                style={{ fontSize: "var(--font-caption)", padding: "5px 10px" }}
                                disabled={busy === `ext-reject-${e.id}`}
                                onClick={() =>
                                  run(`ext-reject-${e.id}`, () =>
                                    reviewExtraction(s.id, e.id, "rejected", user.token)
                                  )
                                }
                              >
                                Reject
                              </button>
                            </div>
                          ) : (
                            <span style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)" }}>
                              {e.status}
                              {e.commitment_id ? (
                                <>
                                  {" · "}
                                  <Link href={`/commitment/${e.commitment_id}`} style={{ color: "var(--accent-primary)" }}>
                                    View commitment
                                  </Link>
                                </>
                              ) : null}
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )
          ) : tab === "contradictions" ? (
            contradictions.length === 0 ? (
              <Empty label="No open contradictions" />
            ) : (
              contradictions.map((c) => (
                <div key={c.id} className="card" style={{ padding: "18px", marginBottom: "12px" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <AlertTriangle size={16} style={{ color: "var(--accent-broken)" }} />
                    <strong>{Math.round(c.confidence * 100)}% confidence</strong>
                  </div>
                  <p style={{ color: "var(--text-secondary)", margin: "8px 0" }}>{c.explanation}</p>
                  <div style={{ display: "flex", gap: "8px" }}>
                    <Link href={`/commitment/${c.existing_commitment_id}`} style={{ color: "var(--accent-primary)", fontSize: "var(--font-caption)" }}>
                      Existing commitment
                    </Link>
                    <button
                      className="btn btn-outline"
                      disabled={busy === `cc-${c.id}`}
                      onClick={() => run(`cc-${c.id}`, () => reviewContradiction(c.id, "confirmed", user.token))}
                    >
                      Confirm
                    </button>
                    <button
                      className="btn btn-outline"
                      disabled={busy === `cd-${c.id}`}
                      onClick={() => run(`cd-${c.id}`, () => reviewContradiction(c.id, "dismissed", user.token))}
                    >
                      Dismiss
                    </button>
                  </div>
                </div>
              ))
            )
          ) : tab === "waiting" ? (
            waiting.length === 0 ? (
              <Empty label="No appeals are waiting for jurors" />
            ) : (
              waiting.map((w) => (
                <div key={w.id} className="card" style={{ padding: "18px", marginBottom: "12px" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <Clock size={16} style={{ color: "var(--accent-disputed)" }} />
                    <Link href={`/commitment/${w.id}`} style={{ color: "var(--text-primary)", fontWeight: 600 }}>
                      {w.title}
                    </Link>
                    <span className="pill" style={{ fontSize: "10px" }}>Waiting for jurors</span>
                  </div>
                  <p style={{ color: "var(--text-secondary)", margin: "8px 0" }}>
                    The jury pool is too small. The scheduler retries every 15 minutes.
                    {" "}
                    Waiting {w.days_waiting} day{w.days_waiting === 1 ? "" : "s"}
                    {w.waiting_since ? ` since ${formatDate(w.waiting_since)}` : ""}.
                  </p>
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
                    <button
                      className="btn btn-outline"
                      disabled={busy === `wait-${w.id}` || !w.can_resolve}
                      onClick={() =>
                        run(`wait-${w.id}`, () => resolveWaitingCommitment(w.id, user.token))
                      }
                    >
                      {busy === `wait-${w.id}` ? "Resolving..." : "Resolve as disputed"}
                    </button>
                    {!w.can_resolve && (
                      <span style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)" }}>
                        Manual resolve opens after 7 days of waiting.
                      </span>
                    )}
                  </div>
                </div>
              ))
            )
          ) : reports.length === 0 ? (
            <Empty label="No pending reports" />
          ) : (
            reports.map((r) => {
              const isBridging = r.kind === "bridging";
              return (
              <div key={r.id} className="card" style={{ padding: "18px", marginBottom: "12px" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                  <Flag size={16} style={{ color: isBridging ? "var(--accent-primary)" : "var(--accent-broken)" }} />
                  <Link href={`/commitment/${r.commitment_id}`} style={{ color: "var(--text-primary)", fontWeight: 600 }}>
                    {r.commitment_title}
                  </Link>
                  {isBridging && (
                    <span className="pill" style={{ fontSize: "10px" }}>Bridging flag</span>
                  )}
                </div>
                <p style={{ color: "var(--text-secondary)", margin: "8px 0" }}>{r.reason}</p>
                <div style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)", marginBottom: "8px" }}>
                  {r.kind === "bridging" || r.kind === "quorum_lost"
                    ? "System flag"
                    : `Reported by @${r.reporter_handle}`}{" "}
                  · {formatDate(r.created_at)}
                </div>
                {isBridging ? (
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
                    <span style={{ color: "var(--accent-primary)", fontSize: "var(--font-caption)", fontWeight: 600 }}>
                      Verified, under review
                    </span>
                    <button
                      className="btn btn-outline"
                      disabled={busy === `bc-${r.id}`}
                      onClick={() =>
                        run(`bc-${r.id}`, () =>
                          resolveBridgingFlag(r.id.replace(/^bridging-/, ""), "clear", user.token)
                        )
                      }
                    >
                      Clear flag
                    </button>
                    <button
                      className="btn btn-outline"
                      disabled={busy === `bs-${r.id}`}
                      onClick={() =>
                        run(`bs-${r.id}`, () =>
                          resolveBridgingFlag(r.id.replace(/^bridging-/, ""), "confirm_sybil", user.token)
                        )
                      }
                    >
                      Confirm sybil
                    </button>
                    <button
                      className="btn btn-primary"
                      disabled={busy === `bp-${r.id}`}
                      onClick={() =>
                        run(`bp-${r.id}`, () =>
                          resolveBridgingFlag(r.id.replace(/^bridging-/, ""), "suspend_accounts", user.token)
                        )
                      }
                    >
                      Suspend accounts
                    </button>
                  </div>
                ) : (
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                    <button
                      className="btn btn-outline"
                      disabled={busy === `rr-${r.id}`}
                      onClick={() => run(`rr-${r.id}`, () => resolveReport(r.id, "reviewed", user.token))}
                    >
                      Mark reviewed
                    </button>
                    <button
                      className="btn btn-outline"
                      disabled={busy === `rd-${r.id}`}
                      onClick={() => run(`rd-${r.id}`, () => resolveReport(r.id, "dismissed", user.token))}
                    >
                      Dismiss
                    </button>
                    <button
                      className="btn btn-primary"
                      disabled={busy === `ra-${r.id}`}
                      onClick={() => run(`ra-${r.id}`, () => resolveReport(r.id, "action_taken", user.token))}
                    >
                      Action taken
                    </button>
                  </div>
                )}
              </div>
              );
            })
          )}
        </>
      )}
    </div>
  );
}

function Empty({ label }: { label: string }) {
  return (
    <div className="card" style={{ padding: "24px", color: "var(--text-secondary)" }}>
      {label}
    </div>
  );
}
