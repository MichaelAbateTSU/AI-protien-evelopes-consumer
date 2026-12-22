import type { Metadata } from "next";
import Link from "next/link";
import { ARTICLES } from "@/lib/articles";

export const metadata: Metadata = { title: "Learn" };

export default function Page() {
  return (
    <div className="page">
      <h1>Skincare, explained plainly</h1>
      <ul className="mt-8 divide-y divide-line border-y border-line">
        {ARTICLES.map((article) => (
          <li key={article.slug} className="py-5">
            <h2><Link href={`/learn/${article.slug}`} className="link">{article.title}</Link></h2>
            <p className="mt-1 text-muted">{article.summary}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
