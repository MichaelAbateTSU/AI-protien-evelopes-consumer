import type { Metadata } from "next";
import { TokenAction } from "@/components/token-action";

export const metadata: Metadata = { title: "Confirm your email", robots: { index: false } };

export default function Page() {
  return (
    <TokenAction
      endpoint="/api/v1/email/confirm"
      title="Confirm your email"
      button="Confirm"
      success="You are confirmed. Every email has an unsubscribe link."
    />
  );
}
