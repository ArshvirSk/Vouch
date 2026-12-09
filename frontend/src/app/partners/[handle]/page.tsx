"use client";

/**
 * Partners / Jurors — shared accountability history from
 * GET /users/{handle}/partners.
 */

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Users } from "lucide-react";
import { getUserPartners, type PartnerRecord } from "@/lib/api";

export default function PartnersPage({
  params,
}: {
  params: Promise<{ handle: string }>;
}) {
  const { handle } = use(params);
  const [partners, setPartners] = useState<PartnerRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setLoadError(false);
      try {
        const data = await getUserPartners(handle);
        if (!cancelled) setPartners(data);
      } catch {
        if (!cancelled) {
          setPartners([]);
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
      style={{ paddingTop: "24px", paddingBottom: "40px", maxWidth: "760px" }}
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

      <h1 style={{ fontSize: "var(--font-title)", fontWeight: 700, marginBottom: "4px" }}>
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
      ) : partners.length === 0 ? (
        <div className="card" style={{ padding: "32px 20px", textAlign: "center", color: "var(--text-secondary)" }}>
          <Users size={28} style={{ color: "var(--accent-primary)", marginBottom: "10px" }} />
          <div style={{ fontSize: "var(--font-subtitle)", fontWeight: 700, color: "var(--text-primary)" }}>
            0 shared jurors
          </div>
          <p style={{ margin: "6px 0 0" }}>
            No one has served on this user&apos;s juries yet.
          </p>
        </div>
      ) : (
        <div>
          {partners.map((partner) => (
            <Link
              key={partner.user_id}
              href={`/profile/${partner.handle}`}
              style={{ textDecoration: "none" }}
            >
              <div
                className="card"
                style={{
                  padding: "16px 18px",
                  marginBottom: "10px",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "16px",
                }}
              >
                <div>
                  <div style={{ fontWeight: 700, color: "var(--text-primary)" }}>
                    @{partner.handle}
                  </div>
                  <div style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)", marginTop: "3px" }}>
                    {partner.shared_commitments} shared · {partner.kept_count} kept ·{" "}
                    {partner.broken_count} broken
                  </div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div style={{ fontWeight: 700, color: "var(--accent-primary)" }}>
                    {partner.reputation_score.toFixed(1)}
                  </div>
                  <div style={{ color: "var(--text-secondary)", fontSize: "10px" }}>reputation</div>
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
