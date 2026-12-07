"use client";

import { useState } from "react";
import { Scale } from "lucide-react";
import { appealCommitment, type Commitment } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export function AppealBox({
  commitment,
  onAppealed,
}: {
  commitment: Commitment;
  onAppealed?: (commitment: Commitment) => void;
}) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const eligible =
    !!user &&
    commitment.status === "disputed" &&
    (commitment.appeal_count ?? 0) < 1 &&
    (user.id === commitment.author_id || user.id === commitment.accountable_id);

  if (!eligible) return null;

  const submit = async () => {
    if (!user || reason.trim().length < 10) {
      setError("Explain the appeal in at least 10 characters.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await appealCommitment(commitment.id, reason.trim(), user.token);
      if (onAppealed) {
        onAppealed(updated);
      } else {
        window.location.reload();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not appeal this verdict");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" style={{ marginBottom: "20px", padding: "18px 20px" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "6px" }}>
        <Scale size={18} style={{ color: "var(--accent-primary)" }} />
        <h3 style={{ fontSize: "var(--font-body)", fontWeight: 600, margin: 0 }}>
          Dispute this verdict
        </h3>
      </div>
      <p style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)", marginTop: 0 }}>
        A disputed verdict can be re-heard once by the seated jurors. The
        original deadline and content hash stay unchanged.
      </p>

      {open ? (
        <>
          <textarea
            className="input"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="What did the jury miss? Point to the evidence."
            style={{ minHeight: "80px", width: "100%" }}
          />
          {error && (
            <p style={{ color: "var(--accent-broken)", fontSize: "var(--font-caption)" }}>
              {error}
            </p>
          )}
          <div style={{ display: "flex", gap: "8px", marginTop: "10px" }}>
            <button className="btn btn-primary" onClick={submit} disabled={busy}>
              {busy ? "Opening appeal..." : "Open appeal"}
            </button>
            <button className="btn btn-outline" onClick={() => setOpen(false)} disabled={busy}>
              Cancel
            </button>
          </div>
        </>
      ) : (
        <button className="btn btn-outline" onClick={() => setOpen(true)}>
          Appeal verdict
        </button>
      )}
    </div>
  );
}
