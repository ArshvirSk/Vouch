"use client";

/**
 * Profile / Reputation — Design Doc §5.5.
 * Stats row, History/As Juror tabs, waveform trend bars, jury accuracy gauge.
 */

import { useState, useEffect, use } from "react";
import {
  getUserProfile,
  getReputationHistory,
  getUserCommitments,
  updateMe,
  optInWhatsApp,
  optOutWhatsApp,
  exportAccount,
  deleteAccount,
  type UserProfile,
  type ReputationEvent,
  type Commitment,
} from "@/lib/api";
import { ReputationGauge } from "@/components/ReputationGauge";
import { WaveformBars } from "@/components/WaveformBars";
import { formatDate } from "@/lib/utils";
import { useAuth } from "@/lib/auth-context";
import Link from "next/link";
import { Flame, Wallet, Key, Loader2 } from "lucide-react";
import { usePrivy, useWallets } from "@privy-io/react-auth";
import { EAS, SchemaEncoder } from "@ethereum-attestation-service/eas-sdk";
import { BrowserProvider } from "ethers";
import { EAS_CONTRACT_ADDRESS, VOUCH_SCHEMA_UID, isSchemaRegistered } from "@/lib/eas";

export default function ProfilePage({
  params,
}: {
  params: Promise<{ handle: string }>;
}) {
  const { handle } = use(params);
  const { user: authUser } = useAuth();
  const { user: privyUser, exportWallet, createWallet, ready, logout } = usePrivy();
  const { wallets } = useWallets();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [events, setEvents] = useState<ReputationEvent[]>([]);
  const [commitments, setCommitments] = useState<Commitment[]>([]);
  const [activeTab, setActiveTab] = useState<"commitments" | "history" | "juror">("commitments");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [wardDraft, setWardDraft] = useState("");
  const [savingWard, setSavingWard] = useState(false);
  const [wardSaved, setWardSaved] = useState(false);
  const [phoneDraft, setPhoneDraft] = useState("");
  const [consentBusy, setConsentBusy] = useState(false);
  const [privacyBusy, setPrivacyBusy] = useState<"export" | "delete" | null>(null);

  useEffect(() => {
    async function load() {
      setLoadError(false);
      try {
        const [profileData, historyData, commitmentsData] = await Promise.all([
          getUserProfile(handle),
          getReputationHistory(handle),
          getUserCommitments(handle),
        ]);
        setProfile(profileData);
        setWardDraft(profileData.user.ward ?? "");
        setEvents(historyData.events);
        setCommitments(commitmentsData);
      } catch {
        // Never fabricate a reputation profile.
        setProfile(null);
        setEvents([]);
        setCommitments([]);
        setLoadError(true);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [handle]);

  const [isMinting, setIsMinting] = useState(false);
  const [mintTxUid, setMintTxUid] = useState<string | null>(null);

  const handleMintReputation = async () => {
    try {
      setIsMinting(true);
      setMintTxUid(null);

      // Find the embedded wallet
      const embeddedWallet = wallets.find((w) => w.walletClientType === "privy");
      if (!embeddedWallet) {
        throw new Error("No embedded wallet found. Please create one first.");
      }

      // Ensure we are on Base Sepolia
      if (embeddedWallet.chainId !== "eip155:84532") {
        await embeddedWallet.switchChain(84532);
      }

      // Guard against the unregistered dev placeholder UID
      if (!isSchemaRegistered) {
        throw new Error(
          "Reputation schema is not registered yet. Set NEXT_PUBLIC_VOUCH_SCHEMA_UID in .env.local (see frontend/scripts/registerSchema.js)."
        );
      }

      // Get an ethers signer from the embedded wallet's EIP-1193 provider
      const ethereumProvider = await embeddedWallet.getEthereumProvider();
      const ethersProvider = new BrowserProvider(ethereumProvider);
      const signer = await ethersProvider.getSigner();

      // Initialize EAS
      const eas = new EAS(EAS_CONTRACT_ADDRESS);
      eas.connect(signer as any);

      // Initialize SchemaEncoder
      const schemaEncoder = new SchemaEncoder("uint256 reputationScore, string handle");
      const encodedData = schemaEncoder.encodeData([
        { name: "reputationScore", value: Math.floor(profile?.user.reputation_score || 0), type: "uint256" },
        { name: "handle", value: profile?.user.handle || "", type: "string" },
      ]);

      // Mint Attestation
      const transaction = await eas.attest({
        schema: VOUCH_SCHEMA_UID,
        data: {
          recipient: embeddedWallet.address,
          expirationTime: BigInt(0),
          revocable: true,
          data: encodedData,
        },
      });

      const newAttestationUID = await transaction.wait();
      setMintTxUid(newAttestationUID);
    } catch (err: any) {
      console.error(err);
      if (err.message?.includes("insufficient funds") || err.message?.includes("gas")) {
        alert("Transaction failed: Your wallet needs Base Sepolia ETH to pay for gas.");
      } else {
        alert(err.message || "Failed to mint reputation");
      }
    } finally {
      setIsMinting(false);
    }
  };

  const handleSaveWard = async () => {
    if (!authUser) return;
    setSavingWard(true);
    setWardSaved(false);
    try {
      const updated = await updateMe(
        { ward: wardDraft.trim() || null },
        authUser.token
      );
      setProfile((prev) =>
        prev ? { ...prev, user: { ...prev.user, ward: updated.ward } } : prev
      );
      setWardDraft(updated.ward ?? "");
      setWardSaved(true);
    } catch (err) {
      alert(err instanceof Error ? err.message : "Could not save your ward");
    } finally {
      setSavingWard(false);
    }
  };

  const handleWhatsAppOptIn = async () => {
    if (!authUser) return;
    setConsentBusy(true);
    try {
      const updated = await optInWhatsApp(phoneDraft.trim(), authUser.token);
      setProfile((prev) =>
        prev
          ? {
              ...prev,
              user: {
                ...prev.user,
                phone_number_masked: updated.phone_number_masked,
                whatsapp_opted_in: updated.whatsapp_opted_in,
                whatsapp_opt_in_at: updated.whatsapp_opt_in_at,
              },
            }
          : prev
      );
      setPhoneDraft("");
    } catch (err) {
      alert(err instanceof Error ? err.message : "Could not save WhatsApp consent");
    } finally {
      setConsentBusy(false);
    }
  };

  const handleExportData = async () => {
    if (!authUser) return;
    setPrivacyBusy("export");
    try {
      const data = await exportAccount(authUser.token);
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "vouch-export.json";
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert(err instanceof Error ? err.message : "Could not export your data");
    } finally {
      setPrivacyBusy(null);
    }
  };

  const handleDeleteAccount = async () => {
    if (!authUser) return;
    const ok = window.confirm(
      "Delete your account? Your handle, email, phone and wallet are erased, and you are removed from open juries. Your public promises stay on the record without your identity. This cannot be undone."
    );
    if (!ok) return;
    setPrivacyBusy("delete");
    try {
      await deleteAccount(authUser.token);
      try {
        await logout();
      } catch {
        // The account is already gone; clearing the local session is enough.
      }
      window.location.href = "/";
    } catch (err) {
      alert(err instanceof Error ? err.message : "Could not delete your account");
      setPrivacyBusy(null);
    }
  };

  const handleWhatsAppOptOut = async () => {
    if (!authUser) return;
    setConsentBusy(true);
    try {
      const updated = await optOutWhatsApp(authUser.token);
      setProfile((prev) =>
        prev
          ? {
              ...prev,
              user: {
                ...prev.user,
                whatsapp_opted_in: updated.whatsapp_opted_in,
                whatsapp_opt_in_at: updated.whatsapp_opt_in_at,
              },
            }
          : prev
      );
    } catch (err) {
      alert(err instanceof Error ? err.message : "Could not withdraw WhatsApp consent");
    } finally {
      setConsentBusy(false);
    }
  };

  if (loading) {
    return (
      <div
        className="container"
        style={{ paddingTop: "60px", textAlign: "center", color: "var(--text-secondary)" }}
      >
        Loading profile...
      </div>
    );
  }

  if (!profile) {
    return (
      <div
        className="container"
        style={{ paddingTop: "60px", textAlign: "center", color: "var(--text-secondary)" }}
      >
        {loadError
          ? "Could not load this profile. The API is unreachable."
          : "Profile not found"}
      </div>
    );
  }

  const isOwnProfile = authUser?.handle === profile.user.handle;

  const commitmentEvents = events.filter(
    (e) => e.reason === "commitment_kept" || e.reason === "commitment_broken"
  );
  const jurorEvents = events.filter(
    (e) => e.reason === "jury_accurate" || e.reason === "jury_inaccurate"
  );

  return (
    <div className="container" style={{ paddingTop: "24px", paddingBottom: "40px" }}>
      {/* Profile header */}
      <div style={{ textAlign: "center", marginBottom: "32px" }}>
        <div
          style={{
            width: "72px",
            height: "72px",
            borderRadius: "50%",
            background: "var(--bg-surface-raised)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            margin: "0 auto 12px",
            fontSize: "var(--font-title)",
            fontWeight: 700,
            color: "var(--accent-primary)",
          }}
        >
          {handle.slice(0, 2).toUpperCase()}
        </div>
        <h1 style={{ fontSize: "var(--font-title)", fontWeight: 700 }}>
          @{handle}
        </h1>
        <p
          style={{
            color: "var(--text-secondary)",
            fontSize: "var(--font-caption)",
            marginTop: "4px",
          }}
        >
          Member since {formatDate(profile.user.created_at)}
        </p>
        {profile.user.ward && (
          <p
            style={{
              color: "var(--text-secondary)",
              fontSize: "var(--font-caption)",
              marginTop: "4px",
            }}
          >
            Ward: {profile.user.ward}
          </p>
        )}
      </div>

      {isOwnProfile && (
        <div
          className="card"
          style={{ padding: "16px 20px", marginBottom: "24px" }}
        >
          <label
            htmlFor="ward"
            style={{ fontWeight: 600, display: "block", marginBottom: "4px" }}
          >
            Your ward
          </label>
          <p
            style={{
              color: "var(--text-secondary)",
              fontSize: "var(--font-caption)",
              margin: "0 0 10px",
            }}
          >
            Civic promises are juried by residents of the promise&apos;s ward.
            Set your ward to join those juries.
          </p>
          <div style={{ display: "flex", gap: "8px" }}>
            <input
              id="ward"
              className="input"
              value={wardDraft}
              onChange={(e) => {
                setWardDraft(e.target.value);
                setWardSaved(false);
              }}
              placeholder="e.g. Ward 12, Koramangala"
              style={{ flex: 1 }}
            />
            <button
              className="btn btn-primary"
              onClick={handleSaveWard}
              disabled={savingWard}
            >
              {savingWard ? "Saving..." : "Save"}
            </button>
          </div>
          {wardSaved && (
            <p
              style={{
                color: "var(--accent-verified)",
                fontSize: "var(--font-caption)",
                margin: "8px 0 0",
              }}
            >
              Ward saved.
            </p>
          )}
        </div>
      )}

      {isOwnProfile && (
        <div className="card" style={{ padding: "16px 20px", marginBottom: "24px" }}>
          <div style={{ fontWeight: 600, marginBottom: "4px" }}>WhatsApp updates</div>
          <p
            style={{
              color: "var(--text-secondary)",
              fontSize: "var(--font-caption)",
              margin: "0 0 10px",
            }}
          >
            WhatsApp is optional. You must opt in before Vouch sends any
            WhatsApp message. You can opt out at any time.
          </p>
          {profile.user.phone_number_masked && (
            <p style={{ fontSize: "var(--font-caption)", margin: "0 0 10px" }}>
              Saved number: {profile.user.phone_number_masked}
            </p>
          )}
          {profile.user.whatsapp_opted_in ? (
            <div style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
              <span style={{ color: "var(--accent-verified)", fontSize: "var(--font-caption)" }}>
                Opted in
              </span>
              <button
                className="btn btn-outline"
                onClick={handleWhatsAppOptOut}
                disabled={consentBusy}
                style={{ fontSize: "var(--font-caption)", padding: "6px 12px" }}
              >
                {consentBusy ? "Saving..." : "Opt out"}
              </button>
            </div>
          ) : (
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              <input
                className="input"
                type="tel"
                value={phoneDraft}
                onChange={(e) => setPhoneDraft(e.target.value)}
                placeholder="+919876543210"
                aria-label="WhatsApp phone number"
                style={{ flex: 1, minWidth: "180px" }}
              />
              <button
                className="btn btn-primary"
                onClick={handleWhatsAppOptIn}
                disabled={consentBusy || !phoneDraft.trim()}
              >
                {consentBusy ? "Saving..." : "Opt in"}
              </button>
            </div>
          )}
        </div>
      )}

      {isOwnProfile && (
        <div className="card" style={{ padding: "16px 20px", marginBottom: "24px" }}>
          <div style={{ fontWeight: 600, marginBottom: "4px" }}>Your data</div>
          <p
            style={{
              color: "var(--text-secondary)",
              fontSize: "var(--font-caption)",
              margin: "0 0 10px",
            }}
          >
            Download a copy of your profile, promises, votes and evidence, or
            delete your account. Deletion erases your identity but keeps your
            public promises for the record.
          </p>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn btn-outline"
              onClick={handleExportData}
              disabled={privacyBusy !== null}
              style={{ fontSize: "var(--font-caption)", padding: "8px 14px" }}
            >
              {privacyBusy === "export" ? "Preparing..." : "Download my data"}
            </button>
            <button
              type="button"
              className="btn btn-outline"
              onClick={handleDeleteAccount}
              disabled={privacyBusy !== null}
              style={{
                fontSize: "var(--font-caption)",
                padding: "8px 14px",
                color: "var(--accent-broken)",
              }}
            >
              {privacyBusy === "delete" ? "Deleting..." : "Delete account"}
            </button>
          </div>
        </div>
      )}

      {/* Stats row — Design Doc §5.5 (Ref B pattern) */}
      <div className="stats-row" style={{ marginBottom: "32px" }}>
        <div className="stat-item">
          <div className="stat-value" style={{ color: "var(--accent-primary)" }}>
            {profile.user.reputation_score.toFixed(1)}
          </div>
          <div className="stat-label">Reputation</div>
        </div>
        <div className="stat-item">
          <div className="stat-value" style={{ color: "var(--accent-primary)", display: "flex", alignItems: "center", justifyContent: "center", gap: "8px" }}>
            <Flame size={28} style={{ marginTop: "-2px" }} /> {profile.user.current_streak}
          </div>
          <div className="stat-label">Streak</div>
        </div>
        <div className="stat-item">
          <div className="stat-value">
            {profile.stats.commitments_met}/{profile.stats.commitments_total}
          </div>
          <div className="stat-label">Kept</div>
        </div>
        <div className="stat-item">
          <div className="stat-value">{profile.stats.jury_accuracy.toFixed(0)}%</div>
          <div className="stat-label">Accuracy</div>
        </div>
      </div>

      {/* Jury accuracy gauge + Waveform bars side by side */}
      <div
        className="card"
        style={{
          display: "flex",
          justifyContent: "space-around",
          alignItems: "center",
          padding: "24px",
          marginBottom: "24px",
        }}
      >
        <div>
          <div
            style={{
              fontSize: "var(--font-caption)",
              color: "var(--text-secondary)",
              marginBottom: "12px",
              textAlign: "center",
            }}
          >
            Jury Accuracy
          </div>
          <ReputationGauge
            value={profile.stats.jury_accuracy}
            label="Accuracy"
            color="var(--accent-verified)"
          />
        </div>
        <div>
          <div
            style={{
              fontSize: "var(--font-caption)",
              color: "var(--text-secondary)",
              marginBottom: "12px",
              textAlign: "center",
            }}
          >
            Reputation Trend
          </div>
          <WaveformBars events={events} />
        </div>
      </div>

      {/* Tabs: Commitments / History / As Juror */}
      <div className="status-strip" style={{ marginBottom: "20px" }}>
        <button
          className={`status-tab ${activeTab === "commitments" ? "active" : ""}`}
          onClick={() => setActiveTab("commitments")}
        >
          Commitments
        </button>
        <button
          className={`status-tab ${activeTab === "history" ? "active" : ""}`}
          onClick={() => setActiveTab("history")}
        >
          History
        </button>
        <button
          className={`status-tab ${activeTab === "juror" ? "active" : ""}`}
          onClick={() => setActiveTab("juror")}
        >
          As Juror
        </button>
      </div>

      {/* Event list */}
      <div>
        {activeTab === "commitments" ? (
          commitments.length === 0 ? (
            <div style={{ textAlign: "center", padding: "32px", color: "var(--text-secondary)" }}>
              No commitments yet
            </div>
          ) : (
            commitments.map((commitment) => (
              <Link key={commitment.id} href={`/commitment/${commitment.id}`} style={{ textDecoration: "none" }}>
                <div className="card animate-in" style={{ marginBottom: "8px", padding: "14px 16px" }}>
                  <div style={{ fontWeight: 600, color: "var(--text-primary)", marginBottom: "4px" }}>
                    {commitment.title}
                  </div>
                  <div style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)", display: "flex", justifyContent: "space-between" }}>
                    <span style={{ 
                      color: commitment.status === "met" ? "var(--accent-verified)" : 
                             commitment.status === "broken" ? "var(--accent-broken)" : 
                             "var(--text-secondary)" 
                    }}>
                      {commitment.status.replace(/_/g, " ").toUpperCase()}
                    </span>
                    <span>{formatDate(commitment.created_at)}</span>
                  </div>
                </div>
              </Link>
            ))
          )
        ) : (activeTab === "history" ? commitmentEvents : jurorEvents).length === 0 ? (
          <div
            style={{
              textAlign: "center",
              padding: "32px",
              color: "var(--text-secondary)",
            }}
          >
            No {activeTab === "history" ? "commitment" : "juror"} events yet
          </div>
        ) : (
          (activeTab === "history" ? commitmentEvents : jurorEvents).map((event) => (
            <div
              key={event.id}
              className="card animate-in"
              style={{
                marginBottom: "8px",
                padding: "14px 16px",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <div>
                <span
                  style={{
                    color:
                      event.delta > 0
                        ? "var(--accent-verified)"
                        : "var(--accent-broken)",
                    fontWeight: 600,
                    marginRight: "8px",
                  }}
                >
                  {event.delta > 0 ? "+" : ""}
                  {event.delta}
                </span>
                <span style={{ color: "var(--text-secondary)" }}>
                  {event.reason.replace(/_/g, " ")}
                </span>
              </div>
              <span
                style={{
                  fontSize: "var(--font-caption)",
                  color: "var(--text-secondary)",
                }}
              >
                {formatDate(event.created_at)}
              </span>
            </div>
          ))
        )}
      </div>

      {/* Link to partners */}
      <Link
        href={`/partners/${handle}`}
        className="btn btn-outline"
        style={{
          width: "100%",
          marginTop: "24px",
          textDecoration: "none",
          display: "block",
          textAlign: "center",
        }}
      >
        View Partners & Jurors ({profile.stats.partner_count})
      </Link>

      {/* Web3 Export & Wallet Section */}
      {authUser?.handle === profile.user.handle && (
        <div style={{ marginTop: "32px", padding: "20px", background: "var(--bg-surface)", borderRadius: "12px", border: "1px solid var(--border-color)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "8px" }}>
            <Wallet size={20} color="var(--accent-primary)" />
            <h3 style={{ fontSize: "var(--font-body)", fontWeight: 600, margin: 0 }}>Embedded Wallet</h3>
          </div>
          <p style={{ fontSize: "var(--font-caption)", color: "var(--text-secondary)", marginBottom: "16px" }}>
            This wallet was automatically created for you by Privy. You can use it to hold stakes and attest to your reputation.
          </p>
          
          <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
            {(() => {
              const embeddedWallet = wallets.find((w) => w.walletClientType === "privy");
              return (
                <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
                  <span style={{ fontSize: "var(--font-caption)", fontWeight: 600, color: "var(--text-secondary)" }}>
                    Wallet Address
                  </span>
                  <div style={{ 
                    fontFamily: "monospace", 
                    background: "var(--bg-surface-raised)", 
                    padding: "8px 12px", 
                    borderRadius: "6px",
                    wordBreak: "break-all",
                    fontSize: "var(--font-caption)"
                  }}>
                    {embeddedWallet ? (
                      embeddedWallet.address
                    ) : ready ? (
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span>No embedded wallet found.</span>
                        <button 
                          className="btn btn-outline" 
                          style={{ padding: "4px 8px", fontSize: "12px" }}
                          onClick={() => createWallet()}
                        >
                          Create Wallet
                        </button>
                      </div>
                    ) : (
                      "Loading wallet..."
                    )}
                  </div>
                </div>
              );
            })()}

            <div style={{ display: "flex", gap: "12px", marginTop: "8px" }}>
              {mintTxUid ? (
                <div style={{ flex: 1, padding: "8px", borderRadius: "8px", border: "1px solid var(--accent-verified)", color: "var(--accent-verified)", textAlign: "center", fontSize: "14px" }}>
                  <span style={{ display: "block", marginBottom: "4px" }}>Minted!</span>
                  <a href={`https://sepolia.basescan.org/tx/${mintTxUid}`} target="_blank" rel="noopener noreferrer" style={{ textDecoration: "underline" }}>
                    View on BaseScan
                  </a>
                </div>
              ) : (
                <button 
                  className="btn btn-primary" 
                  onClick={handleMintReputation}
                  disabled={isMinting}
                  style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: "8px", opacity: isMinting ? 0.7 : 1 }}
                >
                  {isMinting ? <Loader2 size={16} className="animate-spin" /> : null}
                  {isMinting ? "Minting..." : "Mint Reputation"}
                </button>
              )}
              <button 
                className="btn btn-outline" 
                onClick={() => exportWallet()}
                style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: "8px" }}
              >
                <Key size={16} /> Export Key
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

