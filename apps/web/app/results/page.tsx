import type { Metadata } from "next";
import { Results } from "@/components/results";

export const metadata: Metadata = { title: "My routine", robots: { index: false } };

export default function Page() {
  return <Results />;
}
