"use client";

/**
 * Route error boundary. It renders inside the root layout, so the app shell
 * (navigation and footer) stays on screen and only the failed page is
 * replaced. The crash is reported to the API log with its page and the last
 * API request id, and the id is shown so a user can quote it.
 */

import Link from "next/link";
import { useEffect, useState } from "react";
import { reportClientError } from "@/lib/client-error";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const [reference, setReference] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    reportClientError(error, window.location.pathname).then((id) => {
      if (active) setReference(id ?? error.digest ?? null);
    });
    return () => {
      active = false;
    };
  }, [error]);

  return (
    <div style={{ maxWidth: 620, margin: "48px auto", padding: "0 20px" }}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/assets/vouch-emblem.png"
        alt="Vouch"
        style={{ width: 42, height: 42, objectFit: "contain", marginBottom: 16 }}
      />
      <h1 style={{ fontSize: "var(--font-title)", fontWeight: 700, marginBottom: 8 }}>
        Something went wrong on this page
      </h1>
      <p style={{ color: "var(--text-secondary)", marginBottom: 20 }}>
        The rest of Vouch still works. Try this page again, or go back to the feed.
      </p>

      {reference && (
        <p
          data-testid="error-reference"
          style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)", marginBottom: 20 }}
        >
          Reference: <code>{reference}</code>
        </p>
      )}

      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <button type="button" className="btn btn-primary" onClick={() => reset()}>
          Try again
        </button>
        <Link href="/feed" className="btn btn-outline" style={{ textDecoration: "none" }}>
          Back to the feed
        </Link>
      </div>
    </div>
  );
}
