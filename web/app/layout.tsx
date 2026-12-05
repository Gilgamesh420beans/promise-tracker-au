import type { Metadata } from "next";
import Link from "next/link";
import Header from "@/components/Header";
import { api } from "@/lib/api";
import { date } from "@/lib/format";
import "./globals.css";

// Set the AUTHORISED_BY variable in GitHub (e.g. "A. Surname, Brisbane") if legal advice says an authorisation is needed.
const AUTHORISED_BY = process.env.NEXT_PUBLIC_AUTHORISED_BY ?? "";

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
            <span><Link href="/methodology/">How we judge</Link> · <Link href="/claims/">Claims checked</Link> · <Link href="/coverage/">Media coverage</Link> · <a href="mailto:promisetrackerau@gmail.com?subject=Correction">Suggest a correction</a> · <Link href="/support/">Support us</Link> · <a href="/data/snapshot.json">Open data (JSON)</a></span>
            <span>Updated automatically · last run {date(api.generated())}{AUTHORISED_BY ? ` · Authorised by ${AUTHORISED_BY}` : ""}</span>
          </div>
        </footer>
      </body>
    </html>
  );
}
