"use client";

/**
 * Author controls for an open, unjudged commitment: edit the promise or
 * delete it. The backend enforces the same rules; this component hides the
 * controls once evidence, a vote, or an on-chain anchor exists.
 */

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Pencil, Trash2 } from "lucide-react";
import {
  deleteCommitment,
  updateCommitment,
  type Commitment,
} from "@/lib/api";

interface Props {
  commitment: Commitment;
  userId: string;
  token: string;
  onUpdated: (commitment: Commitment) => void;
}

export function CommitmentOwnerControls({
  commitment,
  userId,
  token,
  onUpdated,
}: Props) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(commitment.title);
  const [description, setDescription] = useState(commitment.description ?? "");
  const [condition, setCondition] = useState(commitment.measurable_condition);
  const [deadline, setDeadline] = useState(commitment.deadline.slice(0, 10));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canManage =
    commitment.status === "open" &&
    !commitment.onchain_tx_hash &&
    (commitment.evidence_count ?? 0) === 0 &&
    (commitment.vote_count ?? 0) === 0;

  if (commitment.author_id !== userId || !canManage) return null;

  const handleSave = async () => {
    setBusy(true);
    setError(null);
    try {
      const updated = await updateCommitment(
        commitment.id,
        {
          title: title.trim(),
          description: description.trim(),
          measurable_condition: condition.trim(),
          deadline: `${deadline}T00:00:00`,
        },
        token
      );
      onUpdated(updated);
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the changes");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async () => {
    const ok = window.confirm(
      "Delete this commitment? Its jurors and saved links are removed too. This cannot be undone."
    );
    if (!ok) return;

    setBusy(true);
    setError(null);
    try {
      await deleteCommitment(commitment.id, token);
      router.push("/my-commitments");
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete the commitment");
      setBusy(false);
    }
  };

  if (!editing) {
    return (
      <div
        className="card"
        style={{
          marginBottom: "20px",
          padding: "14px 18px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "12px",
          flexWrap: "wrap",
        }}
      >
        <span style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)" }}>
          You can change or remove this promise until evidence or a vote arrives.
        </span>
        <div style={{ display: "flex", gap: "8px" }}>
          <button
            type="button"
            className="btn btn-outline"
            onClick={() => setEditing(true)}
            disabled={busy}
            style={{ fontSize: "var(--font-caption)", padding: "8px 14px", display: "flex", alignItems: "center", gap: "6px" }}
          >
            <Pencil size={15} /> Edit
          </button>
          <button
            type="button"
            className="btn btn-outline"
            onClick={handleDelete}
            disabled={busy}
            style={{
              fontSize: "var(--font-caption)",
              padding: "8px 14px",
              display: "flex",
              alignItems: "center",
              gap: "6px",
              color: "var(--accent-broken)",
            }}
          >
            <Trash2 size={15} /> Delete
          </button>
        </div>
        {error && (
          <p style={{ width: "100%", margin: 0, color: "var(--accent-broken)", fontSize: "var(--font-caption)" }}>
            {error}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="card animate-in" style={{ marginBottom: "20px", padding: "20px" }}>
      <h3 style={{ fontSize: "var(--font-body)", fontWeight: 600, marginBottom: "14px" }}>
        Edit commitment
      </h3>

      <label style={labelStyle} htmlFor="edit-title">Title</label>
      <input
        id="edit-title"
        className="input"
        value={title}
        maxLength={200}
        onChange={(e) => setTitle(e.target.value)}
        style={{ marginBottom: "12px" }}
      />

      <label style={labelStyle} htmlFor="edit-description">Description</label>
      <textarea
        id="edit-description"
        className="input"
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        style={{ marginBottom: "12px", minHeight: "70px" }}
      />

      <label style={labelStyle} htmlFor="edit-condition">Verifiable condition</label>
      <textarea
        id="edit-condition"
        className="input"
        value={condition}
        onChange={(e) => setCondition(e.target.value)}
        style={{ marginBottom: "12px", minHeight: "70px" }}
      />

      <label style={labelStyle} htmlFor="edit-deadline">Deadline</label>
      <input
        id="edit-deadline"
        className="input"
        type="date"
        value={deadline}
        onChange={(e) => setDeadline(e.target.value)}
        style={{ marginBottom: "12px", maxWidth: "220px" }}
      />

      {error && (
        <p style={{ color: "var(--accent-broken)", fontSize: "var(--font-caption)", marginBottom: "8px" }}>
          {error}
        </p>
      )}

      <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
        <button
          type="button"
          className="btn btn-outline"
          onClick={() => {
            setEditing(false);
            setError(null);
          }}
          disabled={busy}
          style={{ fontSize: "var(--font-caption)", padding: "8px 16px" }}
        >
          Cancel
        </button>
        <button
          type="button"
          className="btn btn-primary"
          onClick={handleSave}
          disabled={busy || !title.trim() || !condition.trim() || !deadline}
          style={{ fontSize: "var(--font-caption)", padding: "8px 16px" }}
        >
          {busy ? "Saving..." : "Save changes"}
        </button>
      </div>
    </div>
  );
}

const labelStyle = {
  display: "block",
  fontSize: "var(--font-caption)",
  color: "var(--text-secondary)",
  marginBottom: "4px",
} as const;
