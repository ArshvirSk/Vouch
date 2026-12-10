#!/usr/bin/env node
/**
 * Refuse a production build when the Playwright auth hook is enabled.
 *
 * NEXT_PUBLIC_E2E_AUTH lets the client show a fake signed-in moderator. It is
 * only meant for `next dev` under Playwright, so any value at build time is an
 * error. The API still enforces real tokens, but the UI must not ship this.
 */
import { pathToFileURL } from "node:url";

export function findE2eAuth(env = process.env) {
  const raw = env.NEXT_PUBLIC_E2E_AUTH;
  if (raw === undefined || raw === "") return null;
  return raw;
}

export function assertNoE2eAuth(env = process.env) {
  const value = findE2eAuth(env);
  if (value !== null) {
    throw new Error(
      `NEXT_PUBLIC_E2E_AUTH is set to "${value}". It enables a fake client ` +
        "session and must not appear in a production build."
    );
  }
}

const invokedDirectly =
  process.argv[1] !== undefined &&
  import.meta.url === pathToFileURL(process.argv[1]).href;

if (invokedDirectly) {
  try {
    assertNoE2eAuth();
    console.log("OK: NEXT_PUBLIC_E2E_AUTH is not set");
  } catch (error) {
    console.error(error.message);
    process.exit(1);
  }
}
