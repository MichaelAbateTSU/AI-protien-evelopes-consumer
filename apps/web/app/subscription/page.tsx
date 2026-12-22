import type { Metadata } from "next";
import { ManageSubscription } from "@/components/manage-subscription";

export const metadata: Metadata = { title: "Manage delivery", robots: { index: false } };

export default function Page() {
  return <ManageSubscription />;
}
