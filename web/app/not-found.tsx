import Link from "next/link";
export default function NotFound() {
  return (
    <div className="wrap stack" style={{ maxWidth: 640 }}>
      <h1>Not found</h1>
      <p className="muted">We couldn&apos;t find that page. It may have moved, or the promise may not be catalogued yet.</p>
      <Link className="btn primary" href="/">Back to home</Link>
    </div>
  );
}
