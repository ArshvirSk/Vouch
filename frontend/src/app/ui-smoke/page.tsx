import { notFound } from "next/navigation";
import { VoteSmoke } from "./vote-smoke";

/**
 * Playwright-only harness for the voting controls. Production builds return
 * 404, so this route is not part of the shipped UI.
 */
export default function UiSmokePage() {
  if (process.env.NODE_ENV === "production") {
    notFound();
  }
  return <VoteSmoke />;
}
