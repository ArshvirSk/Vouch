"use client";

import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  FileCheck2,
  Landmark,
  Briefcase,
  Vote,
  ShieldCheck,
  Sparkles,
  Scale,
  Link2,
  Layers,
  Database,
  Cpu,
} from "lucide-react";
import "./landing.css";

const STEPS = [
  {
    num: "01",
    icon: Sparkles,
    title: "Falsifiable Commitment",
    desc: "Write a promise with a measurable condition and deadline. Google Gemini and heuristic checks reject vague claims upfront.",
  },
  {
    num: "02",
    icon: FileCheck2,
    title: "Structured Evidence",
    desc: "Attach milestones, before/after site photos, links, or public transcript citations with immutable submission timestamps.",
  },
  {
    num: "03",
    icon: Scale,
    title: "Cross-Cluster Jury",
    desc: "Ward-bound and stake-weighted juries vote without seeing live tallies. Cross-cluster bridging prevents coordinated brigading.",
  },
  {
    num: "04",
    icon: Link2,
    title: "On-Chain Reputation",
    desc: "Commitment batches anchor as keccak256 Merkle roots via VouchAnchor while EIP-191 signed scores verify on Polygon Amoy.",
  },
];

const USE_CASES = [
  {
    href: "/civic",
    icon: Landmark,
    tag: "Civic & Ward",
    title: "Public Representative Promises",
    desc: "Track streetlights, water lines, and road repairs by ward. Verified by local residents in English, Hindi, and Marathi.",
    cta: "Browse civic promises",
  },
  {
    href: "/vendors",
    icon: Briefcase,
    tag: "Vendors & Services",
    title: "Contractor & Freelancer Delivery",
    desc: "Lock scope, deliverables, and inspection milestones upfront so service providers build portable proof of kept commitments.",
    cta: "Explore vendor work",
  },
  {
    href: "/dao",
    icon: Vote,
    tag: "DAO & Public Figures",
    title: "Governance & Transcript Tracking",
    desc: "Import DAO proposals or news transcripts, extract testable promises with Gemini, and flag contradictions for moderator review.",
    cta: "Inspect DAO queue",
  },
];

const STACK = [
  {
    icon: Layers,
    layer: "Frontend & Auth",
    items: "Next.js 16 App Router, React 19, TypeScript, Tailwind CSS v4, Privy, Leaflet",
  },
  {
    icon: Database,
    layer: "API & Workers",
    items: "FastAPI, PostgreSQL 16, Redis 7, SQLAlchemy, Alembic, APScheduler",
  },
  {
    icon: Cpu,
    layer: "AI & Notifications",
    items: "Google Gemini structured checks, Resend email, WhatsApp Cloud / Twilio, webhooks",
  },
  {
    icon: ShieldCheck,
    layer: "Contracts & Proofs",
    items: "Solidity 0.8.24, OpenZeppelin, Hardhat, Polygon Amoy, EIP-191 + Merkle roots",
  },
];

export function LandingPage() {
  return (
    <div className="landing-root">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      <div className="landing-grid-overlay" aria-hidden="true" />

      {/* ── Sticky Navigation ── */}
      <header className="landing-nav">
        <div className="landing-nav-inner">
          <Link href="/" className="landing-logo-link">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/assets/vouch-logo.png"
              alt="Vouch"
              className="landing-logo-img"
            />
          </Link>

          <nav className="landing-nav-links" aria-label="Landing navigation">
            <a href="#how-it-works" className="landing-nav-link">
              How it works
            </a>
            <a href="#use-cases" className="landing-nav-link">
              Use cases
            </a>
            <a href="#verification" className="landing-nav-link">
              Verification
            </a>
            <a href="#architecture" className="landing-nav-link">
              Architecture
            </a>
          </nav>

          <div className="landing-nav-actions">
            <Link
              href="/feed"
              className="landing-btn-secondary"
              style={{ padding: "9px 16px", fontSize: "14px", borderRadius: "10px" }}
            >
              Explore Feed
            </Link>
            <Link
              href="/create"
              className="landing-btn-primary"
              style={{ padding: "9px 18px", fontSize: "14px", borderRadius: "10px" }}
            >
              + Make a Promise
            </Link>
          </div>
        </div>
      </header>

      <main id="main-content" tabIndex={-1}>
        <div className="landing-wrap">
          {/* ── Above-the-Fold Hero ── */}
          <section className="landing-hero">
            <div>
              <div className="landing-pill">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src="/assets/vouch-emblem.png" alt="" aria-hidden="true" />
                <span>Promises, Proven.</span>
              </div>

              <h1 className="landing-h1">
                Turn public promises into{" "}
                <span className="landing-h1-accent">verifiable proof.</span>
              </h1>

              <p className="landing-lead">
                Saying you will deliver is free; proving it is not. Vouch pairs
                structured milestone evidence and anti-sybil cross-cluster
                juries with Polygon Amoy Merkle anchoring—so every kept promise
                builds portable reputation.
              </p>

              <div className="landing-cta-row">
                <Link href="/feed" className="landing-btn-primary">
                  Open Live Feed <ArrowRight size={17} />
                </Link>
                <Link href="/create" className="landing-btn-secondary">
                  Create a Commitment
                </Link>
                <a href="#how-it-works" className="landing-nav-link" style={{ paddingLeft: "4px" }}>
                  See how it works →
                </a>
              </div>

              <div className="landing-trust-strip">
                <div className="landing-trust-item">
                  <span className="landing-trust-val">3 Modes</span>
                  <span className="landing-trust-label">Civic · Vendor · DAO</span>
                </div>
                <div className="landing-trust-item">
                  <span className="landing-trust-val">Gemini AI</span>
                  <span className="landing-trust-label">Falsifiability checks</span>
                </div>
                <div className="landing-trust-item">
                  <span className="landing-trust-val">Cross-Cluster</span>
                  <span className="landing-trust-label">Anti-sybil juries</span>
                </div>
                <div className="landing-trust-item">
                  <span className="landing-trust-val">Polygon Amoy</span>
                  <span className="landing-trust-label">Merkle + EIP-191</span>
                </div>
              </div>
            </div>

            {/* ── Interactive-Style Live Product Preview ── */}
            <div className="landing-preview-shell">
              <div className="landing-preview-glow" aria-hidden="true" />
              <div className="landing-preview-card">
                <div className="landing-preview-banner">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/assets/mumbai-hero-banner.png"
                    alt="Mumbai skyline at dusk"
                  />
                  <div className="landing-preview-banner-overlay">
                    <div style={{ fontSize: "12px", color: "#cbd5e1", fontWeight: 600 }}>
                      Bandra West · Ward 12
                    </div>
                    <span className="landing-status-pill">IN VERIFICATION</span>
                  </div>
                </div>

                <div className="landing-preview-body">
                  <div className="landing-badge-row">
                    <span className="landing-cat-pill">
                      <Landmark size={13} /> Civic Promise
                    </span>
                    <span style={{ fontSize: "12px", color: "var(--text-secondary)" }}>
                      5 Seated Jurors · 1 Evidence
                    </span>
                  </div>

                  <div>
                    <div style={{ fontSize: "20px", fontWeight: 700, marginBottom: "4px" }}>
                      Repair 12 streetlights on Market Road
                    </div>
                    <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
                      Demo Corporator · Due Jan 15, 2027
                    </div>
                  </div>

                  <div className="landing-condition-box">
                    <div className="landing-condition-kicker">Verifiable Condition</div>
                    <div style={{ fontSize: "13px", color: "#e2e8f0", lineHeight: 1.45 }}>
                      All 12 streetlights operate after dark, verified via geotagged night photos.
                    </div>
                  </div>

                  <div className="landing-verdict-row">
                    <div className="landing-mini-panel">
                      <div style={{ fontSize: "11px", color: "var(--text-secondary)", marginBottom: "8px" }}>
                        Public Verdict Over Time
                      </div>
                      <svg
                        viewBox="0 0 220 56"
                        width="100%"
                        height="56"
                        aria-hidden="true"
                        style={{ display: "block" }}
                      >
                        <path
                          d="M4 42 C 50 40, 88 28, 132 20 S 185 12, 216 8"
                          fill="none"
                          stroke="#22c55e"
                          strokeWidth="2.5"
                          strokeLinecap="round"
                        />
                        <path
                          d="M4 18 C 60 22, 110 34, 216 44"
                          fill="none"
                          stroke="#ef4444"
                          strokeWidth="2"
                          strokeLinecap="round"
                          opacity="0.75"
                        />
                      </svg>
                    </div>

                    <div className="landing-mini-panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
                      <div style={{ fontSize: "11px", color: "var(--text-secondary)" }}>
                        Consensus Check
                      </div>
                      <div style={{ fontSize: "22px", fontWeight: 800, color: "#22c55e" }}>
                        80% Met
                      </div>
                      <div style={{ fontSize: "11px", color: "#94a3b8" }}>
                        2/2 clusters agree
                      </div>
                    </div>
                  </div>

                  <div className="landing-proof-footer">
                    <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontWeight: 600 }}>
                      <CheckCircle2 size={15} /> Merkle Root Anchored · EIP-191 Signed
                    </span>
                    <span style={{ fontFamily: "ui-monospace, monospace", opacity: 0.9 }}>
                      0x7a4e…91c2
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* ── 4-Step Verification Loop ── */}
          <section id="how-it-works" className="landing-section">
            <div className="landing-section-head">
              <div className="landing-kicker">How It Works</div>
              <h2 className="landing-h2">
                One verifiable primitive from promise to permanent record.
              </h2>
              <p className="landing-sub">
                Every commitment moves through a deterministic lifecycle designed to
                eliminate vague claims, hidden votes, and mutable scores.
              </p>
            </div>

            <div className="landing-steps-grid">
              {STEPS.map(({ num, icon: Icon, title, desc }) => (
                <div key={num} className="landing-step-card">
                  <div className="landing-step-top">
                    <div className="landing-step-icon">
                      <Icon size={20} />
                    </div>
                    <span className="landing-step-num">{num}</span>
                  </div>
                  <h3 style={{ fontSize: "18px", fontWeight: 700, margin: 0 }}>{title}</h3>
                  <p style={{ fontSize: "14px", lineHeight: 1.6, color: "var(--text-secondary)", margin: 0 }}>
                    {desc}
                  </p>
                </div>
              ))}
            </div>
          </section>

          {/* ── Three Use Cases ── */}
          <section id="use-cases" className="landing-section">
            <div className="landing-section-head">
              <div className="landing-kicker">Use Cases</div>
              <h2 className="landing-h2">
                Built for local civic trust, vendor work, and DAO governance.
              </h2>
              <p className="landing-sub">
                Switch effortlessly between ward-level civic promises, contractor
                milestones, and extracted public-figure or governance pledges.
              </p>
            </div>

            <div className="landing-usecases-grid">
              {USE_CASES.map(({ href, icon: Icon, tag, title, desc, cta }) => (
                <Link key={href} href={href} className="landing-usecase-card">
                  <div>
                    <div
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "8px",
                        fontSize: "12px",
                        fontWeight: 700,
                        color: "var(--accent-primary)",
                        marginBottom: "14px",
                      }}
                    >
                      <Icon size={16} /> {tag}
                    </div>
                    <h3 style={{ fontSize: "20px", fontWeight: 700, margin: "0 0 10px" }}>
                      {title}
                    </h3>
                    <p style={{ fontSize: "14px", lineHeight: 1.6, color: "var(--text-secondary)", margin: 0 }}>
                      {desc}
                    </p>
                  </div>
                  <span
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "6px",
                      fontSize: "14px",
                      fontWeight: 600,
                      color: "var(--accent-primary)",
                    }}
                  >
                    {cta} <ArrowRight size={15} />
                  </span>
                </Link>
              ))}
            </div>
          </section>

          {/* ── Anti-Sybil & Cryptographic Proofs ── */}
          <section id="verification" className="landing-section">
            <div className="landing-split">
              <div>
                <div className="landing-kicker">Anti-Sybil &amp; Cryptography</div>
                <h2 className="landing-h2">
                  Verdicts that resist brigading—and proofs anyone can verify.
                </h2>
                <p className="landing-sub" style={{ marginBottom: "26px" }}>
                  Instead of trusting raw vote counts or opaque databases, Vouch
                  checks whether independent juror clusters agree and anchors batch
                  commitments on-chain.
                </p>

                <div className="landing-feature-list">
                  <div className="landing-feature-item">
                    <ShieldCheck size={20} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: "2px" }} />
                    <div>
                      <div style={{ fontWeight: 700, fontSize: "15px", marginBottom: "4px" }}>
                        Cross-Cluster Bridging
                      </div>
                      <div style={{ fontSize: "13px", color: "var(--text-secondary)", lineHeight: 1.55 }}>
                        Average-linkage clustering on historical ballots ensures civic
                        verdicts require support across dissimilar voter groups.
                      </div>
                    </div>
                  </div>
                  <div className="landing-feature-item">
                    <Scale size={20} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: "2px" }} />
                    <div>
                      <div style={{ fontWeight: 700, fontSize: "15px", marginBottom: "4px" }}>
                        Slashable Reputation Bonds &amp; Appeals
                      </div>
                      <div style={{ fontSize: "13px", color: "var(--text-secondary)", lineHeight: 1.55 }}>
                        Jurors stake off-chain reputation when entering pools; voided
                        sybil ballots trigger quorum recovery and clean score recomputation.
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <div className="landing-code-card">
                <div className="landing-code-head">
                  <span>GET /commitments/…/anchor-proof</span>
                  <span style={{ color: "#22c55e" }}>200 OK · Polygon Amoy</span>
                </div>
                <pre className="landing-code-body">
{`{
  "commitment_id": "11111111-1111-4111-8111-111111111111",
  "content_hash": "0x9f2c8b4e...d41a",
  "merkle_root":  "0x7a4e10c3...91c2",
  "contracts": {
    "anchor":     "VouchAnchor.verifyInclusion(leaf, proof, root)",
    "reputation": "VouchReputation.verifyAttestation(user, score, sig)"
  },
  "signature_scheme": "EIP-191",
  "verified": true
}`}
                </pre>
              </div>
            </div>
          </section>

          {/* ── Full-Stack Architecture ── */}
          <section id="architecture" className="landing-section">
            <div className="landing-section-head">
              <div className="landing-kicker">Architecture</div>
              <h2 className="landing-h2">Engineered end-to-end for production.</h2>
              <p className="landing-sub">
                Multilingual UI, async Python workers, advisory-locked cron jobs,
                observability endpoints, and Solidity contracts in one cohesive stack.
              </p>
            </div>

            <div className="landing-stack-grid">
              {STACK.map(({ icon: Icon, layer, items }) => (
                <div key={layer} className="landing-stack-card">
                  <Icon size={20} color="var(--accent-primary)" style={{ marginBottom: "12px" }} />
                  <div style={{ fontSize: "16px", fontWeight: 700, marginBottom: "6px" }}>
                    {layer}
                  </div>
                  <div style={{ fontSize: "13px", lineHeight: 1.6, color: "var(--text-secondary)" }}>
                    {items}
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* ── Closing CTA ── */}
          <section style={{ paddingTop: "12px" }}>
            <div className="landing-cta-box">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/assets/vouch-emblem.png"
                alt="Vouch emblem"
                style={{ width: "44px", height: "44px", objectFit: "contain", marginBottom: "16px" }}
              />
              <div className="landing-kicker" style={{ marginBottom: "8px" }}>
                Promises, Proven.
              </div>
              <h2 className="landing-h2" style={{ maxWidth: "600px" }}>
                Put verifiable proof behind every commitment.
              </h2>
              <p className="landing-sub" style={{ maxWidth: "520px", marginBottom: "28px" }}>
                Explore active civic and vendor commitments in your ward, or create a
                falsifiable promise in under a minute.
              </p>
              <div className="landing-cta-row" style={{ marginBottom: 0, justifyContent: "center" }}>
                <Link href="/feed" className="landing-btn-primary">
                  Explore Live Feed <ArrowRight size={17} />
                </Link>
                <Link href="/create" className="landing-btn-secondary">
                  Create a Commitment
                </Link>
              </div>
            </div>
          </section>

          {/* ── Footer ── */}
          <footer className="landing-footer">
            <div className="landing-footer-inner">
              <div style={{ display: "flex", alignItems: "center", gap: "14px" }}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src="/assets/vouch-logo.png"
                  alt="Vouch"
                  style={{ height: "22px", width: "auto", display: "block" }}
                />
                <span style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
                  Promises, Proven.
                </span>
              </div>

              <div className="landing-footer-links">
                <Link href="/feed" className="landing-nav-link">Feed</Link>
                <Link href="/civic" className="landing-nav-link">Civic</Link>
                <Link href="/vendors" className="landing-nav-link">Vendors</Link>
                <Link href="/nearby" className="landing-nav-link">Nearby</Link>
                <Link href="/dao" className="landing-nav-link">DAO</Link>
                <Link href="/moderation" className="landing-nav-link">Moderation</Link>
              </div>

              <div style={{ fontSize: "12px", color: "var(--text-secondary)" }}>
                Built by Arshvir Singh Kalsi · MIT License
              </div>
            </div>
          </footer>
        </div>
      </main>
    </div>
  );
}
