import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { AppShell } from "@/components/AppShell";
import { AuthProvider } from "@/lib/auth-context";
import { I18nProvider } from "@/lib/i18n";
import { AreaProvider } from "@/lib/area-context";
import { GeoDevStub } from "@/lib/geo-dev-stub";
import { Web3Providers } from "@/components/Providers";

// Inter is bundled (SIL Open Font License, see src/app/fonts/OFL.txt) so a
// build or dev server never has to download a font from Google.
const inter = localFont({
  src: "./fonts/inter-latin.woff2",
  variable: "--font-inter",
  weight: "100 900",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Vouch — Promises, Proven.",
  description:
    "Promises, Proven. Decentralized accountability platform — make commitments, submit evidence, and get verified by your community.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} h-full`}>
      <body
        className="min-h-full flex flex-col"
        style={{ fontFamily: "var(--font-inter), -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" }}
      >
        <GeoDevStub />
        <Web3Providers>
          <AuthProvider>
            <I18nProvider>
              <AreaProvider>
                <AppShell>{children}</AppShell>
              </AreaProvider>
            </I18nProvider>
          </AuthProvider>
        </Web3Providers>
      </body>
    </html>
  );
}
