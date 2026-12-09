"use client";

import { VoteButtons } from "@/components/VoteButtons";
import { useI18n } from "@/lib/i18n";

export function VoteSmoke() {
  const { t } = useI18n();
  return (
    <div className="container" style={{ paddingTop: "40px", maxWidth: "540px" }}>
      <h1 style={{ fontSize: "var(--font-title)", fontWeight: 700, marginBottom: "8px" }}>
        {t("commitment.castVote")}
      </h1>
      <p style={{ color: "var(--text-secondary)", marginBottom: "24px" }}>
        {t("invite.help")}
      </p>
      <VoteButtons onVote={() => {}} />
    </div>
  );
}
