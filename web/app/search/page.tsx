import type { Metadata } from "next";
import { api } from "@/lib/api";
import SearchClient from "@/components/SearchClient";

export const metadata: Metadata = { title: "Search" };

export default async function Search() {
  const items = (await api.promises()).map(({ id, title, jurisdiction, status, portfolio, topics }) =>
    ({ id, title, jurisdiction, status, portfolio, topics }));
  return (
    <div className="wrap stack" style={{ maxWidth: 900 }}>
      <h1>Search</h1>
      <SearchClient items={items} />
    </div>
  );
}
