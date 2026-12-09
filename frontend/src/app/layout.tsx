import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/AppShell";
import { AuthProvider } from "@/lib/auth-context";
import { I18nProvider } from "@/lib/i18n";
import { AreaProvider } from "@/lib/area-context";
import { GeoDevStub } from "@/lib/geo-dev-stub";
import { Web3Providers } from "@/components/Providers";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

export const metadata: Metadata = {
  title: "Vouch — Hold Me Accountable",
  description:
    "Decentralized accountability platform. Make commitments, submit evidence, get verified by your peers.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} h-full`}>
      <body className="min-h-full flex flex-col" style={{ fontFamily: "'Inter', sans-serif" }}>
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
