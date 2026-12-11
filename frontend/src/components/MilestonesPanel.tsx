"use client";

import { useCallback, useEffect, useState } from "react";
import {
  createMilestone,
  listMilestones,
  submitMilestone,
  verifyMilestone,
  type MilestoneList,
} from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDate } from "@/lib/utils";
import { Check, Circle, Flag, Plus } from "lucide-react";

export function MilestonesPanel({
  commitmentId,
  authorId,
}: {
  commitmentId: string;
  authorId: string;
}) {
  const { user } = useAuth();
  const [data, setData] = useState<MilestoneList | null>(null);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [title, setTitle] = useState("");
  const [detail, setDetail] = useState("");
  const [targetDate, setTargetDate] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isAuthor = !!user && user.id === authorId;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await listMilestones(commitmentId));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load milestones");
    } finally {
      setLoading(false);
    }
  }, [commitmentId]);

  useEffect(() => {
    load();
  }, [load]);

  const run = async (key: string, action: () => Promise<unknown>) => {
    setBusy(key);
    setError(null);
    try {
      await action();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusy(null);
    }
  };

  const add = async () => {
    if (!user || title.trim().length < 3) {
      setError("Give the milestone a title of at least 3 characters.");
      return;
    }
    setBusy("create");
    setError(null);
    try {
      const result = await createMilestone(
        commitmentId,
        {
          title: title.trim(),
          detail: detail.trim() || undefined,
          target_date: targetDate ? new Date(`${targetDate}T00:00:00Z`).toISOString() : null,
        },
        user.token
      );
      setData(result);
      setTitle("");
      setDetail("");
      setTargetDate("");
      setShowForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add milestone");
    } finally {
      setBusy(null);
    }
  };

  if (loading) {
    return (
      <div className="card" style={{ padding: "18px", marginBottom: "20px", color: "var(--text-secondary)" }}>
        Loading milestones...
      </div>
    );
  }

  const milestones = data?.milestones ?? [];
  if (milestones.length === 0 && !isAuthor) return null;

  // An older or partial response can omit progress. Treat that as no
  // progress so the card never renders "NaN%".
  const progress = Number.isFinite(data?.progress)
    ? Math.min(1, Math.max(0, data!.progress))
    : 0;
  const progressPct = Math.round(progress * 100);

  return (
    <div className="card" style={{ padding: "18px 20px", marginBottom: "20px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <Flag size={18} style={{ color: "var(--accent-primary)" }} />
          <h3 style={{ fontSize: "var(--font-body)", fontWeight: 600, margin: 0 }}>
            Milestones
          </h3>
        </div>
        <span style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)" }}>
          {`${progressPct}% weighted complete`}
        </span>
      </div>

      <div
        style={{
          height: "6px",
          borderRadius: "3px",
          background: "var(--border-subtle)",
          margin: "12px 0 14px",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${progressPct}%`,
            background: "var(--accent-verified, #22c55e)",
          }}
        />
      </div>

      {milestones.length === 0 ? (
        <p style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)", margin: 0 }}>
          No milestones yet. Break the promise into checkpoints so progress is visible.
        </p>
      ) : (
        milestones.map((m) => (
          <div
            key={m.id}
            style={{
              display: "flex",
              justifyContent: "space-between",
              gap: "12px",
              padding: "10px 0",
              borderTop: "1px solid var(--border-subtle)",
            }}
          >
            <div style={{ display: "flex", gap: "8px", alignItems: "flex-start" }}>
              {m.status === "verified" ? (
                <Check size={16} style={{ color: "var(--accent-verified)", marginTop: "2px" }} />
              ) : (
                <Circle size={16} style={{ color: "var(--text-secondary)", marginTop: "2px" }} />
              )}
              <div>
                <div style={{ fontWeight: 600 }}>{m.title}</div>
                {m.detail && (
                  <div style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)" }}>
                    {m.detail}
                  </div>
                )}
                <div style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)" }}>
                  {m.status.replace(/_/g, " ")}
                  {m.target_date ? ` · due ${formatDate(m.target_date)}` : ""}
                </div>
              </div>
            </div>
            <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
              {isAuthor && (m.status === "pending" || m.status === "submitted") && (
                <button
                  className="btn btn-outline"
                  style={{ fontSize: "var(--font-caption)", padding: "5px 10px" }}
                  disabled={busy === `submit-${m.id}`}
                  onClick={() =>
                    run(`submit-${m.id}`, () =>
                      submitMilestone(commitmentId, m.id, user!.token)
                    )
                  }
                >
                  {m.status === "submitted" ? "Resubmit" : "Mark complete"}
                </button>
              )}
              {!isAuthor && user && m.status === "submitted" && (
                <>
                  <button
                    className="btn btn-primary"
                    style={{ fontSize: "var(--font-caption)", padding: "5px 10px" }}
                    disabled={busy === `verify-${m.id}`}
                    onClick={() =>
                      run(`verify-${m.id}`, () =>
                        verifyMilestone(commitmentId, m.id, "verified", user.token)
                      )
                    }
                  >
                    Verify
                  </button>
                  <button
                    className="btn btn-outline"
                    style={{ fontSize: "var(--font-caption)", padding: "5px 10px" }}
                    disabled={busy === `reject-${m.id}`}
                    onClick={() =>
                      run(`reject-${m.id}`, () =>
                        verifyMilestone(commitmentId, m.id, "pending", user.token)
                      )
                    }
                  >
                    Reject
                  </button>
                </>
              )}
            </div>
          </div>
        ))
      )}

      {isAuthor &&
        (showForm ? (
          <div style={{ marginTop: "14px", borderTop: "1px solid var(--border-subtle)", paddingTop: "12px" }}>
            <input
              className="input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Milestone title"
              style={{ width: "100%", marginBottom: "8px" }}
            />
            <textarea
              className="input"
              value={detail}
              onChange={(e) => setDetail(e.target.value)}
              placeholder="What evidence will show this is done? (optional)"
              style={{ width: "100%", minHeight: "60px", marginBottom: "8px" }}
            />
            <input
              className="input"
              type="date"
              value={targetDate}
              onChange={(e) => setTargetDate(e.target.value)}
              style={{ marginBottom: "8px" }}
            />
            <div style={{ display: "flex", gap: "8px" }}>
              <button className="btn btn-primary" onClick={add} disabled={busy === "create"}>
                {busy === "create" ? "Adding..." : "Add milestone"}
              </button>
              <button className="btn btn-outline" onClick={() => setShowForm(false)}>
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <button
            className="btn btn-outline"
            onClick={() => setShowForm(true)}
            style={{ marginTop: "12px", display: "inline-flex", alignItems: "center", gap: "5px" }}
          >
            <Plus size={14} /> Add milestone
          </button>
        ))}

      {error && (
        <p style={{ color: "var(--accent-broken)", fontSize: "var(--font-caption)", marginBottom: 0 }}>
          {error}
        </p>
      )}
    </div>
  );
}
