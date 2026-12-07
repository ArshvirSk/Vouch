"use client";

/**
 * Reusable commitments list — shared by Civic, Vendors, Nearby,
 * My Commitments pages. Same data logic as the Home feed, parameterized
 * by category ("" = all categories).
 */

import { useState, useEffect } from "react";
import { listCommitments, type Commitment } from "@/lib/api";
import { CommitmentCard } from "./CommitmentCard";

const STATUS_TABS = [
  { key: "all", label: "All" },
  { key: "open", label: "Open" },
  { key: "evidence_submitted", label: "Awaiting Evidence" },
  { key: "in_verification", label: "In Verification" },
  { key: "resolved", label: "Resolved" },
];

export function CommitmentListPage({ category }: { category: string }) {
  const [commitments, setCommitments] = useState<Commitment[]>([]);
  const [activeTab, setActiveTab] = useState("all");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);

  useEffect(() => {
    async function load() {
      setLoading(true);
      setLoadError(false);
      try {
        const statusParam =
          activeTab === "all" || activeTab === "resolved" ? undefined : activeTab;
        const data = await listCommitments({
          ...(statusParam ? { status: statusParam } : {}),
          ...(category ? { category } : {}),
        });
        let filtered = data.commitments;
        if (activeTab === "resolved") {
          filtered = filtered.filter((c) =>
            ["met", "broken", "disputed"].includes(c.status)
          );
        }
        setCommitments(filtered);
      } catch {
        setCommitments([]);
        setLoadError(true);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [activeTab, category]);

  return (
    <>
      <div className="status-strip" style={{ marginBottom: "16px" }}>
        {STATUS_TABS.map((tab) => (
          <button
            key={tab.key}
            className={`status-tab ${activeTab === tab.key ? "active" : ""}`}
            onClick={() => setActiveTab(tab.key)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {loading ? (
        <div
          style={{
            textAlign: "center",
            padding: "60px 0",
            color: "var(--text-secondary)",
          }}
        >
          Loading commitments...
        </div>
      ) : loadError ? (
        <div
          style={{
            textAlign: "center",
            padding: "60px 20px",
            color: "var(--text-secondary)",
            border: "1px dashed var(--border-subtle)",
            borderRadius: "12px",
          }}
        >
          <p style={{ color: "var(--text-primary)", fontWeight: 600, marginBottom: "4px" }}>
            Could not load commitments
          </p>
          <p style={{ margin: 0 }}>The API is unreachable. Nothing is being shown in its place.</p>
        </div>
      ) : commitments.length === 0 ? (
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            textAlign: "center",
            padding: "60px 20px",
            color: "var(--text-secondary)",
          }}
        >
          <p
            style={{
              fontSize: "var(--font-subtitle)",
              marginBottom: "8px",
              color: "var(--text-primary)",
            }}
          >
            Nothing here yet
          </p>
          <p style={{ margin: 0 }}>
            {category === "civic"
              ? "Log a promise from a local official to get your ward's ledger started."
              : category === "vendor"
                ? "Log a contractor's job promise to start their track record."
                : "Create your first commitment to get started."}
          </p>
        </div>
      ) : (
        commitments.map((c) => <CommitmentCard key={c.id} commitment={c} />)
      )}
    </>
  );
}

