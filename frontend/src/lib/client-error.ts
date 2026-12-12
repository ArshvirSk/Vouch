/**
 * Sends a browser crash to the API log.
 *
 * The report carries the page and the last API request id, so the crash sits
 * next to the request that produced it. A failed report is ignored: a page
 * that is already broken must not break again.
 */

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

let lastRequestId: string | null = null;

/** Remember the API request id of the last response the app received. */
export function rememberRequestId(id: string | null) {
  if (id) lastRequestId = id;
}

function detailsOf(error: unknown): { message: string; stack?: string } {
  if (error instanceof Error) {
    return { message: error.message || error.name, stack: error.stack };
  }
  return { message: String(error) };
}

/** Report a crash and return the request id to show to the user, if any. */
export async function reportClientError(error: unknown, page: string): Promise<string | null> {
  const { message, stack } = detailsOf(error);
  try {
    const res = await fetch(`${API_BASE}/client-errors`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      keepalive: true,
      body: JSON.stringify({
        message: message.slice(0, 2000),
        stack: stack?.slice(0, 8000),
        page: page.slice(0, 500),
        request_id: lastRequestId,
        user_agent:
          typeof navigator === "undefined" ? null : navigator.userAgent.slice(0, 500),
      }),
    });
    if (!res.ok) return lastRequestId;
    const body = (await res.json().catch(() => null)) as { request_id?: string | null } | null;
    return body?.request_id ?? lastRequestId;
  } catch {
    return lastRequestId;
  }
}
