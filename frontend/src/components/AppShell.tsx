"use client";

/**
 * App Shell — persistent top bar + left sidebar (India redesign).
 * Wraps every page: logo, centered search ("/" shortcut), Explore link,
 * notification bell, + New Commitment, user chip; sidebar with
 * Home/Civic/Vendors/Nearby + My Commitments/My Activity/Saved + promo card.
 * Uses existing color tokens only.
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Search,
  Home,
  Landmark,
  Briefcase,
  MapPin,
  CheckCircle,
  BarChart3,
  Bookmark,
  ChevronDown,
  ChevronRight,
  ShieldCheck,
  Vote,
  Plus,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { useI18n, type Locale, type MessageKey } from "@/lib/i18n";
import type { ComponentType } from "react";

type NavItem = {
  href: string;
  labelKey: MessageKey;
  icon: ComponentType<{ size?: number }>;
  exact?: boolean;
  chevron?: boolean;
};
import { NotificationBell } from "./NotificationBell";

const NAV_MAIN: NavItem[] = [
  { href: "/feed", labelKey: "shell.home", icon: Home, exact: true },
  { href: "/civic", labelKey: "shell.civic", icon: Landmark, chevron: true },
  { href: "/vendors", labelKey: "shell.vendors", icon: Briefcase, chevron: true },
  { href: "/nearby", labelKey: "shell.nearby", icon: MapPin },
];

const NAV_SECONDARY: NavItem[] = [
  { href: "/my-commitments", labelKey: "shell.myCommitments", icon: CheckCircle },
  { href: "/my-activity", labelKey: "shell.myActivity", icon: BarChart3 },
  { href: "/saved", labelKey: "shell.saved", icon: Bookmark },
  { href: "/dao", labelKey: "shell.dao", icon: Vote },
  { href: "/moderation", labelKey: "shell.moderation", icon: ShieldCheck },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, login, logout, isAuthenticated } = useAuth();
  const { locale, setLocale, t } = useI18n();
  const [userMenuOpen, setUserMenuOpen] = useState(false);

  // "/" focuses search
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement;
      const typing =
        target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.isContentEditable;
      if (e.key === "/" && !typing) {
        e.preventDefault();
        document.getElementById("topbar-search-input")?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const isActive = (href: string, exact?: boolean) =>
    exact ? pathname === href : pathname.startsWith(href);

  // Public marketing landing page owns its own full-bleed layout and navbar.
  if (pathname === "/") {
    return <>{children}</>;
  }

  return (
    <div className="shell">
      <a href="#main-content" className="skip-link">
        {t("shell.skip")}
      </a>
      <aside className="sidebar" aria-label="Primary navigation">
        <Link href="/" className="sidebar-brand">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src="/assets/vouch-logo.png"
            alt="Vouch"
            className="sidebar-brand-logo"
          />
        </Link>

        {NAV_MAIN.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className={`sidebar-item ${isActive(item.href, item.exact) ? "active" : ""}`}
          >
            <span className="sidebar-item-icon">
              <item.icon size={18} />
            </span>
            {t(item.labelKey)}
            {item.chevron && (
              <span className="sidebar-item-chevron">
                <ChevronRight size={15} />
              </span>
            )}
          </Link>
        ))}

        <div className="sidebar-divider" />

        {NAV_SECONDARY.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className={`sidebar-item ${isActive(item.href) ? "active" : ""}`}
          >
            <span className="sidebar-item-icon">
              <item.icon size={18} />
            </span>
            {t(item.labelKey)}
          </Link>
        ))}

        {/* Promo card — static, not a link */}
        <div className="sidebar-promo">
          <div className="sidebar-promo-icon">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/assets/vouch-emblem.png"
              alt=""
              aria-hidden
              style={{ width: "18px", height: "18px", objectFit: "contain" }}
            />
          </div>
          <div className="sidebar-promo-title">
            {t("shell.promoTitle")}
          </div>
          <div className="sidebar-promo-sub">
            {t("shell.promoSub")}
          </div>
          <svg
            className="sidebar-promo-wave"
            viewBox="0 0 232 46"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            aria-hidden
          >
            <path
              d="M0 46 C 40 20, 70 40, 110 26 S 190 8, 232 22 L 232 46 Z"
              fill="rgba(255, 107, 53, 0.16)"
            />
            <path
              d="M0 46 C 50 32, 90 44, 130 34 S 200 22, 232 30 L 232 46 Z"
              fill="rgba(255, 107, 53, 0.22)"
            />
          </svg>
        </div>
      </aside>

      <div className="shell-main">
        <header className="topbar">
          {/* Mobile-only brand (sidebar is hidden under 960px) */}
          <Link
            href="/"
            className="sidebar-brand"
            style={{ display: "none" }}
            data-mobile-brand
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/assets/vouch-logo.png"
              alt="Vouch"
              className="mobile-brand-logo"
            />
          </Link>

          <div className="topbar-search">
            <span className="topbar-search-icon">
              <Search size={15} />
            </span>
            <input
              id="topbar-search-input"
              type="search"
              aria-label={t("shell.search")}
              placeholder={`${t("shell.search")}...`}
              onKeyDown={(e) => {
                if (e.key === "Enter" && e.currentTarget.value.trim()) {
                  router.push(`/explore?q=${encodeURIComponent(e.currentTarget.value.trim())}`);
                }
              }}
            />
            <span className="topbar-search-kbd">/</span>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "14px" }}>
            <Link
              href="/explore"
              className="topbar-explore"
              style={{
                color: "var(--text-secondary)",
                textDecoration: "none",
                fontSize: "var(--font-body)",
              }}
            >
              {t("shell.explore")}
            </Link>
            <NotificationBell />
            <Link
              href="/create"
              className="btn btn-primary topbar-create"
              style={{ padding: "8px 18px", fontSize: "var(--font-caption)" }}
            >
              {t("shell.newCommitment")}
            </Link>

            <select
              aria-label="Language"
              value={locale}
              onChange={(e) => setLocale(e.target.value as Locale)}
              style={{
                background: "var(--bg-surface-raised)",
                color: "var(--text-primary)",
                border: "1px solid var(--border-subtle)",
                borderRadius: "8px",
                padding: "6px 8px",
                fontSize: "var(--font-caption)",
              }}
            >
              <option value="en">EN</option>
              <option value="hi">हिंदी</option>
              <option value="mr">मराठी</option>
            </select>

            {isAuthenticated ? (
              <div style={{ position: "relative" }}>
                <button
                  className="user-chip"
                  aria-expanded={userMenuOpen}
                  aria-haspopup="menu"
                  onClick={() => setUserMenuOpen((v) => !v)}
                >
                  <span className="user-chip-avatar">
                    {(user?.handle ?? "U").slice(0, 2).toUpperCase()}
                  </span>
                  @{user?.handle ?? "you"}
                  <ChevronDown size={14} />
                </button>
                {userMenuOpen && (
                  <div
                    style={{
                      position: "absolute",
                      top: "calc(100% + 6px)",
                      right: 0,
                      minWidth: "160px",
                      background: "var(--bg-surface-raised)",
                      border: "1px solid var(--border-subtle)",
                      borderRadius: "10px",
                      padding: "6px",
                      zIndex: 100,
                      boxShadow: "0 8px 24px rgba(0,0,0,0.5)",
                    }}
                  >
                    <Link
                      href={`/profile/${user?.handle}`}
                      onClick={() => setUserMenuOpen(false)}
                      className="sidebar-item"
                      style={{ fontSize: "var(--font-caption)" }}
                    >
                      {t("shell.profile")}
                    </Link>
                    <button
                      onClick={() => {
                        setUserMenuOpen(false);
                        logout();
                      }}
                      className="sidebar-item"
                      style={{ fontSize: "var(--font-caption)", color: "var(--accent-broken)" }}
                    >
                      {t("shell.logout")}
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <button
                onClick={login}
                className="btn btn-primary"
                style={{ padding: "8px 18px", fontSize: "var(--font-caption)" }}
              >
                {t("shell.signIn")}
              </button>
            )}
          </div>
        </header>

        <main id="main-content" tabIndex={-1}>
          {children}
        </main>
      </div>

      <nav className="mobile-nav" aria-label="Mobile primary navigation">
        {NAV_MAIN.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className={`mobile-nav-item ${isActive(item.href, item.exact) ? "active" : ""}`}
          >
            <item.icon size={20} />
            <span>{t(item.labelKey)}</span>
          </Link>
        ))}
        <Link
          href="/create"
          className={`mobile-nav-item ${isActive("/create") ? "active" : ""}`}
        >
          <Plus size={20} />
          <span>{t("shell.createShort")}</span>
        </Link>
      </nav>
    </div>
  );
}
