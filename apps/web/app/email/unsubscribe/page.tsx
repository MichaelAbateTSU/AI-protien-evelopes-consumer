import type { Metadata } from "next";
import { TokenAction } from "@/components/token-action";

export const metadata: Metadata = { title: "Unsubscribe", robots: { index: false } };

export default function Page() {
  return (
    <TokenAction
      endpoint="/api/v1/email/unsubscribe"
      title="Unsubscribe"
      button="Stop marketing emails"
      success="You are unsubscribed. We will still email you about orders you place."
    />
  );
}
