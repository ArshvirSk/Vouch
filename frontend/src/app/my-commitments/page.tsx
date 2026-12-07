"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { getUserCommitments, type Commitment } from "@/lib/api";
import { CommitmentCard } from "@/components/CommitmentCard";
import { useAuth } from "@/lib/auth-context";

export default function MyCommitmentsPage() {
  const { user } = useAuth();
  const [commitments, setCommitments] = useState<Commitment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
        const data = await getUserCommitments(user.handle);
        if (!cancelled) setCommitments(data);
      } catch (err) {
        if (!cancelled) {
          setCommitments([]);
          setError(err instanceof Error ? err.message : "Could not load your commitments");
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

  return (
    <div className="shell-content">
      <h1 style={{ fontSize: "var(--font-display)", fontWeight: 700, marginBottom: "4px" }}>
        My commitments
      </h1>
      <p style={{ color: "var(--text-secondary)", marginBottom: "24px" }}>
        Commitments you made, or that you are accountable for as a public figure.
      </p>

      {!user ? (
        <div className="card" style={{ padding: "24px", color: "var(--text-secondary)" }}>
          Sign in to see the commitments on your record.
        </div>
      ) : loading ? (
        <div style={{ padding: "40px 0", textAlign: "center", color: "var(--text-secondary)" }}>
          Loading your commitments...
        </div>
      ) : error ? (
        <div className="card" style={{ padding: "24px", color: "var(--accent-broken)" }}>
          {error}
        </div>
      ) : commitments.length === 0 ? (
        <div className="card" style={{ padding: "24px", color: "var(--text-secondary)" }}>
          You have not made or been linked to any commitments yet.{" "}
          <Link href="/create" style={{ color: "var(--accent-primary)" }}>
            Create one
          </Link>
          .
        </div>
      ) : (
        commitments.map((c) => <CommitmentCard key={c.id} commitment={c} />)
      )}
    </div>
  );
}
