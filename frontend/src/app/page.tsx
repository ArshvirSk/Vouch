"use client";

/**
 * Home / Recent Commitments feed — redesign stages 1–3.
 * Hero banner (stage 2) + Recent Commitments section with the new
 * image-left card variant (stage 3).
 */

import { useState, useEffect } from "react";
import { type Commitment } from "@/lib/api";
import { CommitmentFeedCard } from "@/components/CommitmentFeedCard";
import { HeroBanner } from "@/components/HeroBanner";
import { HomeRightRail } from "@/components/HomeRightRail";
import { LocationPrompt } from "@/components/LocationPrompt";

/**
 * Filter row per the reference: "All" is a filled pill; the rest are text
 * tabs. Civic/Vendors filter by category; the remainder by status.
 */
const FEED_FILTERS = [
  { key: "all", label: "All" },
  { key: "civic", label: "Civic" },
  { key: "vendor", label: "Vendors" },
  { key: "open", label: "Open" },
  { key: "evidence_submitted", label: "Awaiting Evidence" },
  { key: "in_verification", label: "In Verification" },
  { key: "resolved", label: "Resolved" },
];

export default function HomePage() {
  const [commitments, setCommitments] = useState<Commitment[]>([]);
  const [activeFilter, setActiveFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);

  useEffect(() => {
    async function load() {
      setLoading(true);
      setLoadError(false);
      try {
        const { listCommitments } = await import("@/lib/api");

        const isCategory = ["civic", "vendor"].includes(activeFilter);
        const isStatus = !["all", "resolved"].includes(activeFilter);

        const data = await listCommitments({
          ...(isCategory ? { category: activeFilter } : {}),
          ...(isStatus ? { status: activeFilter } : {}),
        });

        let filtered = data.commitments;
        if (activeFilter === "resolved") {
          filtered = filtered.filter((c) =>
            ["met", "broken", "disputed"].includes(c.status)
          );
        }
        setCommitments(filtered);
      } catch {
        // Never substitute fabricated commitments for a trust feed.
        setCommitments([]);
        setLoadError(true);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [activeFilter]);

  return (
    <div
      style={{
        display: "flex",
        alignItems: "flex-start",
        justifyContent: "flex-start",
        gap: "32px",
        flex: 1,
        minWidth: 0,
        width: "100%",
        padding: "0 28px 40px",
      }}
    >
      {/* Main column — narrower center, sidebars carry more width */}
      <div
        className="shell-content"
        style={{ flex: "1 1 0%", maxWidth: "none", minWidth: 0, margin: 0, padding: "24px 0 0" }}
      >
        <HeroBanner />

        {/* First-visit location consent — explanation before the browser dialog */}
        <LocationPrompt />

        {/* Recent Commitments header */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: "14px",
          }}
        >
          <h2 style={{ fontSize: "var(--font-title)", fontWeight: 700, margin: 0 }}>
            Recent Commitments
          </h2>
          <a
            href="/explore"
            style={{
              color: "var(--accent-primary)",
              textDecoration: "none",
              fontSize: "var(--font-caption)",
              fontWeight: 600,
            }}
          >
            View all →
          </a>
        </div>

        {/* Filter row: All as filled pill, rest as text tabs (existing
          status-tab component restyled by sizing only) */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "4px",
            marginBottom: "20px",
            flexWrap: "wrap",
          }}
        >
          {FEED_FILTERS.map((f) => {
            const active = activeFilter === f.key;
            if (f.key === "all") {
              return (
                <button
                  key={f.key}
                  className={`pill ${active ? "active" : ""}`}
                  onClick={() => setActiveFilter(f.key)}
                  style={{ padding: "7px 18px" }}
                >
                  {f.label}
                </button>
              );
            }
            return (
              <button
                key={f.key}
                className={`status-tab ${active ? "active" : ""}`}
                onClick={() => setActiveFilter(f.key)}
                style={{
                  padding: "7px 12px",
                  borderRadius: "100px",
                  background: active ? "rgba(255, 107, 53, 0.12)" : "transparent",
                  color: active ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                {f.label}
              </button>
            );
          })}
        </div>

        {/* Feed */}
        {loading ? (
          <div style={{ textAlign: "center", padding: "60px 0", color: "var(--text-secondary)" }}>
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
              Could not load the feed
            </p>
            <p style={{ margin: 0 }}>The API is unreachable. No demo commitments are shown.</p>
          </div>
        ) : commitments.length === 0 ? (
          <div
            style={{
              textAlign: "center",
              padding: "60px 20px",
              color: "var(--text-secondary)",
            }}
          >
            Nothing here for this filter yet.
          </div>
        ) : (
          commitments.map((c) => <CommitmentFeedCard key={c.id} commitment={c} />)
        )}
      </div>

      {/* Right rail — Quick Create / Your Impact / Active in Your Area */}
      <HomeRightRail />
    </div>
  );
}
