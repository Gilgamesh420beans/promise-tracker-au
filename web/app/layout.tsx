import type { Metadata } from "next";
import Link from "next/link";
import Header from "@/components/Header";
import { api } from "@/lib/api";
import { date } from "@/lib/format";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Promise Tracker AU — did they do what they said?", template: "%s · Promise Tracker AU" },
  description: "Non-partisan tracker of Australian political promises, with the evidence behind every status and a reliability score for every source.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-AU">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700;800;900&family=IBM+Plex+Mono:wght@500;600&display=swap" />
      </head>
      <body>
        <a href="#main" className="skip">Skip to content</a>
        <Header />
        <main id="main">{children}</main>
        <footer className="site-footer">
          <div className="wrap">
            <span><Link href="/methodology/">How we judge</Link> · <Link href="/claims/">Claims checked</Link> · <Link href="/coverage/">Media coverage</Link> · <a href="mailto:corrections@example.org">Suggest a correction</a> · <Link href="/support/">Support us</Link> · <a href="/data/snapshot.json">Open data (JSON)</a></span>
            <span>Updated automatically · last run {date(api.generated())} · Authorised by [name, address]</span>
          </div>
        </footer>
      </body>
    </html>
  );
}
