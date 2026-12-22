import type { Metadata } from "next";
import { ReactionForm } from "@/components/reaction-form";

export const metadata: Metadata = { title: "Report a reaction" };

export default function Page() {
  return (
    <div className="page max-w-3xl">
      <h1>Report a reaction</h1>
      <p className="mt-3 text-lg">
        Stop using the product. If your symptoms are severe or getting worse, contact a medical professional
        or call 911 now. This form is not monitored around the clock.
      </p>
      <ReactionForm />
    </div>
  );
}
