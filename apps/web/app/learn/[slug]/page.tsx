import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ARTICLES } from "@/lib/articles";

type Props = { params: Promise<{ slug: string }> };

export const dynamicParams = false;
export const generateStaticParams = () => ARTICLES.map(({ slug }) => ({ slug }));

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const article = ARTICLES.find((a) => a.slug === slug);
  return {
    title: article?.title,
    description: article?.summary,
    robots: { index: Boolean(article?.reviewed) },
  };
}

export default async function Page({ params }: Props) {
  const { slug } = await params;
  const article = ARTICLES.find((a) => a.slug === slug);
  if (!article) notFound();
  return (
    <div className="page">
      <article className="prose-page">
        <h1>{article.title}</h1>
        <p className={article.reviewed ? "text-muted" : "notice"}>
          {article.reviewed
            ? `Reviewed by ${article.reviewed.by} on ${article.reviewed.on}.`
            : "Draft: a cosmetic chemist has not reviewed this article yet."}
        </p>
        {article.sections.map((section) => (
          <section key={section.heading}>
            <h2>{section.heading}</h2>
            {section.body.map((text) => <p key={text}>{text}</p>)}
          </section>
        ))}
        <Link href="/assessment" className="button mt-8">Find my routine</Link>
      </article>
    </div>
  );
}
