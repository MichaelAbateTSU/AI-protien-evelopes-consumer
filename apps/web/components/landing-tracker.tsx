"use client";

import { useEffect } from "react";
import { track } from "@/lib/browser";

export function LandingTracker() {
  useEffect(() => track("landing_viewed"), []);
  return null;
}
