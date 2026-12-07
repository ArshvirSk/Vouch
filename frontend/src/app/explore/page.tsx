"use client";

/**
 * Explore Page — Public commitments feed with server-side search.
 * Uses the project's vanilla CSS design system.
 */

import { Suspense, useState, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { listCommitments, type Commitment } from "@/lib/api";
import { CommitmentCard } from "@/components/CommitmentCard";
import { Globe, TrendingUp, Users, Search } from "lucide-react";

export default function ExplorePage() {
  return (
    <Suspense
      fallback={
        <div
          className="container"
          style={{ paddingTop: "60px", textAlign: "center", color: "var(--text-secondary)" }}
        >
          Loading public commitments...
        </div>
      }
    >
      <ExploreContent />
    </Suspense>
  );
}

function ExploreContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const q = searchParams.get("q")?.trim() ?? "";

  const [searchInput, setSearchInput] = useState(q);
  const [commitments, setCommitments] = useState<Commitment[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setSearchInput(q);
    let cancelled = false;

    async function load() {
      setLoading(true);
      try {
        const data = await listCommitments({
          q: q || undefined,
          public_only: true,
        });
        if (!cancelled) setCommitments(data.commitments);
      } catch {
        if (!cancelled) setCommitments([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [q]);

  return (
    <div className="container" style={{ paddingTop: "24px", paddingBottom: "40px" }}>
      {/* Header */}
      <div style={{ marginBottom: "32px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "8px" }}>
          <Globe size={28} style={{ color: "var(--accent-primary)" }} />
          <h1
            style={{
              fontSize: "var(--font-display)",
              fontWeight: 700,
              margin: 0,
            }}
          >
            Explore Public Pledges
          </h1>
        </div>
        <p
          style={{
            color: "var(--text-secondary)",
            fontSize: "var(--font-body)",
            maxWidth: "600px",
          }}
        >
          Hold public figures and organizations accountable. Join jury pools and
          help verify high-stakes commitments.
        </p>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            const next = searchInput.trim();
            router.push(next ? `/explore?q=${encodeURIComponent(next)}` : "/explore");
          }}
          style={{ display: "flex", gap: "8px", marginTop: "16px", maxWidth: "520px" }}
        >
          <div style={{ position: "relative", flex: 1 }}>
            <Search
              size={16}
              style={{
                position: "absolute",
                left: "12px",
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--text-secondary)",
              }}
            />
            <input
              className="input"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search by promise, official, ward..."
              aria-label="Search public pledges"
              style={{ width: "100%", paddingLeft: "34px" }}
            />
          </div>
          <button className="btn btn-primary" type="submit">
            Search
          </button>
        </form>
      </div>

      {/* Stats bar */}
      <div
        style={{
          display: "flex",
          gap: "24px",
          marginBottom: "24px",
          padding: "16px 20px",
          background: "var(--surface-elevated)",
          borderRadius: "var(--radius-lg)",
          border: "1px solid var(--border-subtle)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <TrendingUp size={16} style={{ color: "var(--accent-primary)" }} />
          <span style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)" }}>
            {commitments.length} public pledge{commitments.length !== 1 ? "s" : ""}
            {q ? ` matching “${q}”` : ""}
          </span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <Users size={16} style={{ color: "var(--accent-secondary, var(--accent-primary))" }} />
          <span style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)" }}>
            Open for community verification
          </span>
        </div>
      </div>

      {/* Commitment list */}
      {loading ? (
        <div
          style={{
            textAlign: "center",
            padding: "60px 0",
            color: "var(--text-secondary)",
          }}
        >
          Loading public commitments...
        </div>
      ) : commitments.length === 0 ? (
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            textAlign: "center",
            padding: "60px 20px",
            color: "var(--text-secondary)",
            background: "var(--surface-elevated)",
            borderRadius: "var(--radius-lg)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <Globe size={48} style={{ marginBottom: "16px", opacity: 0.4 }} />
          <p style={{ fontSize: "var(--font-subtitle)", marginBottom: "8px", color: "var(--text-primary)" }}>
            {q ? `No public pledges match “${q}”` : "No public commitments yet"}
          </p>
          <p style={{ margin: 0 }}>
            {q
              ? "Try a different name, ward, or phrase."
              : "Public pledges from verified figures will appear here."}
          </p>
        </div>
      ) : (
        commitments.map((c) => <CommitmentCard key={c.id} commitment={c} />)
      )}
    </div>
  );
}
