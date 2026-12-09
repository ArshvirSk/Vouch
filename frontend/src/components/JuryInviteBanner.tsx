"use client";

import { useState } from "react";
import { Check, X } from "lucide-react";
import { respondToJuryInvite, type JuryInvite } from "@/lib/api";

export function JuryInviteBanner({
  commitmentId,
  invite,
  token,
  onUpdated,
}: {
  commitmentId: string;
  invite: JuryInvite;
  token: string;
  onUpdated: (status: "accepted" | "declined") => void;
}) {
  const [busy, setBusy] = useState<"accepted" | "declined" | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (invite.invite_status !== "pending") return null;

  const respond = async (decision: "accepted" | "declined") => {
    setBusy(decision);
    setError(null);
    try {
      await respondToJuryInvite(commitmentId, decision, token);
      onUpdated(decision);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not respond to the invite");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div
      className="card"
      style={{
        margin: "16px 28px 0",
        padding: "14px 18px",
        display: "flex",
        alignItems: "center",
        gap: "12px",
        flexWrap: "wrap",
        borderColor: "var(--accent-primary)",
      }}
    >
      <div style={{ flex: 1, minWidth: "220px" }}>
        <div style={{ fontWeight: 700, marginBottom: "2px" }}>Jury invite</div>
        <div style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)" }}>
          Accept to join this jury. Only accepted jurors can vote.
        </div>
        {error && (
          <div style={{ color: "var(--accent-broken)", fontSize: "var(--font-caption)", marginTop: "4px" }}>
            {error}
          </div>
        )}
      </div>
      <button
        className="btn btn-primary"
        disabled={busy !== null}
        onClick={() => respond("accepted")}
        style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}
      >
        <Check size={15} /> {busy === "accepted" ? "Accepting..." : "Accept"}
      </button>
      <button
        className="btn btn-outline"
        disabled={busy !== null}
        onClick={() => respond("declined")}
        style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}
      >
        <X size={15} /> {busy === "declined" ? "Declining..." : "Decline"}
      </button>
    </div>
  );
}
