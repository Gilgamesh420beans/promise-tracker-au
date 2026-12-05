"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

export default function Header() {
  const path = usePathname() ?? "/";
  const federal = path.startsWith("/gov/FED") || path.startsWith("/federal");
  const state = path.startsWith("/states") || (path.startsWith("/gov/") && !federal);
  return (
    <header className="site-header">
      <div className="wrap">
        <Link href="/" className="brand" aria-label="Promise Tracker AU, home">
          <span className="brand-mark" aria-hidden="true">PT</span>
          <span>Promise Tracker <span>AU</span></span>
        </Link>
        <nav className="level" aria-label="Level of government">
          <Link href="/states/" aria-current={state ? "page" : undefined}>STATE GOVERNMENT</Link>
          <Link href="/gov/FED/" aria-current={federal ? "page" : undefined}>FEDERAL GOVERNMENT</Link>
        </nav>
        <form className="search" role="search" action="/search/">
          <label htmlFor="site-q" className="sr-only">Search promises</label>
          <input id="site-q" name="q" type="search" placeholder="Search promises…" />
        </form>
        <Link href="/support/" className="chip" style={{ fontWeight: 800 }}>Support us</Link>
      </div>
    </header>
  );
}
