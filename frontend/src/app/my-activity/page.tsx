"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { getUserActivity, type UserActivity } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDate } from "@/lib/utils";

type Tab = "votes" | "evidence" | "reputation";

export default function MyActivityPage() {
  const { user } = useAuth();
  const [activity, setActivity] = useState<UserActivity | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("votes");

  useEffect(() => {
    let cancelled = false;

    async function load() {
      if (!user) {
        setLoading(false);
        return;
      }
      setLoading(true);
      setError(null);
      try {
        const data = await getUserActivity(user.handle);
        if (!cancelled) setActivity(data);
      } catch (err) {
        if (!cancelled) {
          setActivity(null);
          setError(err instanceof Error ? err.message : "Could not load your activity");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [user]);

  const empty = (label: string) => (
    <div className="card" style={{ padding: "24px", color: "var(--text-secondary)" }}>
      No {label} yet.
    </div>
  );

  return (
    <div className="shell-content">
      <h1 style={{ fontSize: "var(--font-display)", fontWeight: 700, marginBottom: "4px" }}>
        My activity
      </h1>
      <p style={{ color: "var(--text-secondary)", marginBottom: "24px" }}>
        Your votes, evidence, and reputation history.
      </p>

      {!user ? (
        <div className="card" style={{ padding: "24px", color: "var(--text-secondary)" }}>
          Sign in to see your activity.
        </div>
      ) : loading ? (
        <div style={{ padding: "40px 0", textAlign: "center", color: "var(--text-secondary)" }}>
          Loading your activity...
        </div>
      ) : error ? (
        <div className="card" style={{ padding: "24px", color: "var(--accent-broken)" }}>
          {error}
        </div>
      ) : activity ? (
        <>
          <div className="status-strip" style={{ marginBottom: "20px" }}>
            <button
              className={`status-tab ${tab === "votes" ? "active" : ""}`}
              onClick={() => setTab("votes")}
            >
              Votes ({activity.votes.length})
            </button>
            <button
              className={`status-tab ${tab === "evidence" ? "active" : ""}`}
              onClick={() => setTab("evidence")}
            >
              Evidence ({activity.evidence.length})
            </button>
            <button
              className={`status-tab ${tab === "reputation" ? "active" : ""}`}
              onClick={() => setTab("reputation")}
            >
              Reputation ({activity.reputation.length})
            </button>
          </div>

          {tab === "votes" &&
            (activity.votes.length === 0
              ? empty("votes")
              : activity.votes.map((v) => (
                  <Link
                    key={v.id}
                    href={`/commitment/${v.commitment_id}`}
                    style={{ textDecoration: "none" }}
                  >
                    <div className="card" style={{ marginBottom: "8px", padding: "14px 16px" }}>
                      <div style={{ fontWeight: 600, color: "var(--text-primary)" }}>
                        {v.commitment_title}
                      </div>
                      <div
                        style={{
                          fontSize: "var(--font-caption)",
                          color: "var(--text-secondary)",
                          marginTop: "4px",
                        }}
                      >
                        Voted <strong>{v.vote}</strong>
                        {v.reason ? ` — ${v.reason}` : ""} · {formatDate(v.voted_at)}
                      </div>
                    </div>
                  </Link>
                )))}

          {tab === "evidence" &&
            (activity.evidence.length === 0
              ? empty("evidence")
              : activity.evidence.map((e) => (
                  <Link
                    key={e.id}
                    href={`/commitment/${e.commitment_id}`}
                    style={{ textDecoration: "none" }}
                  >
                    <div className="card" style={{ marginBottom: "8px", padding: "14px 16px" }}>
                      <div style={{ fontWeight: 600, color: "var(--text-primary)" }}>
                        {e.commitment_title}
                      </div>
                      <div
                        style={{
                          fontSize: "var(--font-caption)",
                          color: "var(--text-secondary)",
                          marginTop: "4px",
                        }}
                      >
                        {e.type.toUpperCase()} evidence · {formatDate(e.submitted_at)}
                      </div>
                    </div>
                  </Link>
                )))}

          {tab === "reputation" &&
            (activity.reputation.length === 0
              ? empty("reputation changes")
              : activity.reputation.map((r) => (
                  <div
                    key={r.id}
                    className="card"
                    style={{
                      marginBottom: "8px",
                      padding: "14px 16px",
                      display: "flex",
                      justifyContent: "space-between",
                    }}
                  >
                    <div>
                      <span
                        style={{
                          color: r.delta >= 0 ? "var(--accent-verified)" : "var(--accent-broken)",
                          fontWeight: 600,
                          marginRight: "8px",
                        }}
                      >
                        {r.delta > 0 ? "+" : ""}
                        {r.delta}
                      </span>
                      <span style={{ color: "var(--text-secondary)" }}>
                        {r.reason.replace(/_/g, " ")}
                      </span>
                    </div>
                    <span style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)" }}>
                      {formatDate(r.created_at)}
                    </span>
                  </div>
                )))}
        </>
      ) : null}
    </div>
  );
}
