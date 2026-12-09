"use client";

import { CommitmentListPage } from "@/components/CommitmentListPage";
import { useI18n } from "@/lib/i18n";

export default function CivicPage() {
  const { t } = useI18n();
  return (
    <div className="shell-content">
      <h1 style={{ fontSize: "var(--font-display)", fontWeight: 700, marginBottom: "4px" }}>
        {t("civic.title")}
      </h1>
      <p style={{ color: "var(--text-secondary)", marginBottom: "24px" }}>
        {t("civic.subtitle")}
      </p>
      <CommitmentListPage category="civic" />
    </div>
  );
}
