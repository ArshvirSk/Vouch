"use client";

import { useEffect, useState } from "react";
import { Bookmark } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import {
  getSavedStatus,
  saveCommitment,
  unsaveCommitment,
} from "@/lib/api";

export function SaveButton({ commitmentId }: { commitmentId: string }) {
  const { user } = useAuth();
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    if (!user) {
      setSaved(false);
      return;
    }
    getSavedStatus(commitmentId, user.token)
      .then((res) => {
        if (!cancelled) setSaved(res.saved);
      })
      .catch(() => {
        if (!cancelled) setSaved(false);
      });
    return () => {
      cancelled = true;
    };
  }, [commitmentId, user]);

  if (!user) return null;

  const toggle = async () => {
    setBusy(true);
    try {
      if (saved) {
        await unsaveCommitment(commitmentId, user.token);
        setSaved(false);
      } else {
        await saveCommitment(commitmentId, user.token);
        setSaved(true);
      }
    } catch {
      // Keep the previous state; the page can still be read.
    } finally {
      setBusy(false);
    }
  };

  return (
    <button
      className="btn btn-outline"
      onClick={toggle}
      disabled={busy}
      style={{
        fontSize: "var(--font-caption)",
        padding: "6px 12px",
        display: "inline-flex",
        alignItems: "center",
        gap: "5px",
      }}
      aria-pressed={saved}
    >
      <Bookmark size={14} fill={saved ? "currentColor" : "none"} />
      {saved ? "Saved" : "Save"}
    </button>
  );
}
