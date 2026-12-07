"use client";

import { useCallback, useEffect, useState } from "react";
import {
  daoProposalToSource,
  importDaoProposal,
  listDaoProposals,
  type DaoProposal,
} from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDate } from "@/lib/utils";
import { Vote, Plus } from "lucide-react";

export default function DaoPage() {
  const { user } = useAuth();
  const [proposals, setProposals] = useState<DaoProposal[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    dao_name: "",
    external_id: "",
    title: "",
    description: "",
    url: "",
    proposer: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await listDaoProposals();
      setProposals(data.proposals);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load DAO proposals");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const add = async () => {
    if (!user) return;
    setBusy("create");
    setError(null);
    try {
      await importDaoProposal(
        {
          dao_name: form.dao_name.trim(),
          external_id: form.external_id.trim(),
          title: form.title.trim(),
          description: form.description.trim() || undefined,
          url: form.url.trim() || undefined,
          proposer: form.proposer.trim() || undefined,
        },
        user.token
      );
      setForm({
        dao_name: "",
        external_id: "",
        title: "",
        description: "",
        url: "",
        proposer: "",
      });
      setShowForm(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not import proposal");
    } finally {
      setBusy(null);
    }
  };

  const toSource = async (id: string) => {
    if (!user) return;
    setBusy(`source-${id}`);
    setError(null);
    try {
      await daoProposalToSource(id, user.token);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send proposal to moderation");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="shell-content">
      <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "4px" }}>
        <Vote size={26} style={{ color: "var(--accent-primary)" }} />
        <h1 style={{ fontSize: "var(--font-display)", fontWeight: 700, margin: 0 }}>
          DAO proposals
        </h1>
      </div>
      <p style={{ color: "var(--text-secondary)", marginBottom: "20px" }}>
        Import on-chain proposals, then push them into the source/extraction
        queue so their promises become tracked commitments.
      </p>

      {user && (
        <div style={{ marginBottom: "20px" }}>
          {showForm ? (
            <div className="card" style={{ padding: "18px" }}>
              <h3 style={{ marginTop: 0 }}>Import a proposal</h3>
              <div style={{ display: "grid", gap: "8px" }}>
                <input
                  className="input"
                  placeholder="DAO name"
                  value={form.dao_name}
                  onChange={(e) => setForm({ ...form, dao_name: e.target.value })}
                />
                <input
                  className="input"
                  placeholder="External proposal id"
                  value={form.external_id}
                  onChange={(e) => setForm({ ...form, external_id: e.target.value })}
                />
                <input
                  className="input"
                  placeholder="Title"
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                />
                <textarea
                  className="input"
                  placeholder="Description (at least 20 characters)"
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  style={{ minHeight: "80px" }}
                />
                <input
                  className="input"
                  placeholder="Proposal URL (optional)"
                  value={form.url}
                  onChange={(e) => setForm({ ...form, url: e.target.value })}
                />
                <input
                  className="input"
                  placeholder="Proposer (optional)"
                  value={form.proposer}
                  onChange={(e) => setForm({ ...form, proposer: e.target.value })}
                />
              </div>
              <div style={{ display: "flex", gap: "8px", marginTop: "10px" }}>
                <button className="btn btn-primary" onClick={add} disabled={busy === "create"}>
                  {busy === "create" ? "Importing..." : "Import proposal"}
                </button>
                <button className="btn btn-outline" onClick={() => setShowForm(false)}>
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <button
              className="btn btn-primary"
              onClick={() => setShowForm(true)}
              style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}
            >
              <Plus size={16} /> Import proposal
            </button>
          )}
        </div>
      )}

      {error && (
        <div className="card" style={{ padding: "16px", marginBottom: "16px", color: "var(--accent-broken)" }}>
          {error}
        </div>
      )}

      {loading ? (
        <div style={{ padding: "40px 0", textAlign: "center", color: "var(--text-secondary)" }}>
          Loading proposals...
        </div>
      ) : proposals.length === 0 ? (
        <div className="card" style={{ padding: "24px", color: "var(--text-secondary)" }}>
          No DAO proposals imported yet.
        </div>
      ) : (
        proposals.map((p) => (
          <div key={p.id} className="card" style={{ padding: "18px", marginBottom: "12px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: "12px" }}>
              <div>
                <strong>{p.title}</strong>
                <div style={{ color: "var(--text-secondary)", fontSize: "var(--font-caption)", marginTop: "4px" }}>
                  {p.dao_name} · {p.external_id} · {p.status} · {formatDate(p.created_at)}
                </div>
              </div>
              {user && p.status === "pending" && (
                <button
                  className="btn btn-outline"
                  disabled={busy === `source-${p.id}`}
                  onClick={() => toSource(p.id)}
                >
                  {busy === `source-${p.id}` ? "Sending..." : "Send to moderation"}
                </button>
              )}
              {p.source_document_id && (
                <span style={{ color: "var(--accent-verified)", fontSize: "var(--font-caption)" }}>
                  In moderation queue
                </span>
              )}
            </div>
            {p.description && (
              <p style={{ color: "var(--text-secondary)", marginBottom: "6px" }}>{p.description}</p>
            )}
            {p.url && (
              <a href={p.url} target="_blank" rel="noreferrer" style={{ color: "var(--accent-primary)", fontSize: "var(--font-caption)" }}>
                Open proposal
              </a>
            )}
          </div>
        ))
      )}
    </div>
  );
}
