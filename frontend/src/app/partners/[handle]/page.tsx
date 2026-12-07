"use client";

/**
 * Partners / Jurors — shared accountability history.
 *
 * The backend exposes a partner *count* on the profile but not the roster
 * yet, so this page shows the real count and an explicit empty state rather
 * than inventing people and kept-promise totals.
 */

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Users } from "lucide-react";
import { getUserProfile, type UserProfile } from "@/lib/api";

export default function PartnersPage({
  params,
}: {
  params: Promise<{ handle: string }>;
}) {
  const { handle } = use(params);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setLoadError(false);
      try {
        const data = await getUserProfile(handle);
        if (!cancelled) setProfile(data);
      } catch {
        if (!cancelled) {
          setProfile(null);
          setLoadError(true);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [handle]);

  return (
    <div
      className="container"
      style={{ paddingTop: "24px", paddingBottom: "40px" }}
    >
      <Link
        href={`/profile/${handle}`}
        style={{
          color: "var(--text-secondary)",
          textDecoration: "none",
          fontSize: "var(--font-caption)",
          display: "flex",
          alignItems: "center",
          gap: "4px",
          marginBottom: "20px",
        }}
      >
        <ArrowLeft size={16} /> Back to Profile
      </Link>

      <h1
        style={{
          fontSize: "var(--font-title)",
          fontWeight: 700,
          marginBottom: "4px",
        }}
      >
        Partners & Jurors
      </h1>
      <p style={{ color: "var(--text-secondary)", marginBottom: "24px" }}>
        People @{handle} has shared accountability with
      </p>

      {loading ? (
        <div style={{ textAlign: "center", padding: "48px", color: "var(--text-secondary)" }}>
          Loading…
        </div>
      ) : loadError ? (
        <div
          style={{
            textAlign: "center",
            padding: "48px 20px",
            color: "var(--text-secondary)",
            border: "1px dashed var(--border-subtle)",
            borderRadius: "12px",
          }}
        >
          Could not load this profile. The API is unreachable.
        </div>
      ) : (
        <div
          className="card"
          style={{
            padding: "32px 20px",
            textAlign: "center",
            color: "var(--text-secondary)",
          }}
        >
          <Users size={28} style={{ color: "var(--accent-primary)", marginBottom: "10px" }} />
          <div style={{ fontSize: "var(--font-subtitle)", fontWeight: 700, color: "var(--text-primary)" }}>
            {profile?.stats.partner_count ?? 0} shared juror{profile?.stats.partner_count === 1 ? "" : "s"}
          </div>
          <p style={{ margin: "6px 0 0" }}>
            The per-partner breakdown is not available yet. Counts above come
            directly from the profile API.
          </p>
        </div>
      )}
    </div>
  );
}
