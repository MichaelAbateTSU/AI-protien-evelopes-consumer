"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { request, words, type Options, type Recommendation } from "@/lib/api";
import { addRoutine, referralCode, track } from "@/lib/browser";
import { authHeaders } from "@/lib/supabase";
import { useSubmit } from "./use-submit";

type Answers = {
  skin_feel?: string;
  primary_goal?: string;
  frustration?: string;
  preferred_texture?: string;
  fragrance_free?: string;
  excluded_groups: string[];
  excluded_ingredients: string[];
  routine_time?: string;
  shave_frequency?: string;
  maximum_products?: string;
  owned_categories: string[];
  budget: string;
  age_range?: string;
};

type SingleName = Exclude<
  keyof Answers,
  "excluded_groups" | "excluded_ingredients" | "owned_categories" | "budget"
>;

const SINGLE: Record<SingleName, { label: string; options: [string, string][] }> = {
  skin_feel: {
    label: "How does your skin usually feel a few hours after washing?",
    options: [
      ["oily", "Oily"],
      ["dry", "Dry or tight"],
      ["combination", "Oily in some places, dry in others"],
      ["comfortable", "Comfortable"],
      ["unsure", "Not sure"],
    ],
  },
  primary_goal: {
    label: "What matters most to you?",
    options: [
      ["less_greasy", "Feeling less greasy"],
      ["less_dry", "Feeling less dry"],
      ["even_look", "A more even look"],
      ["shave_comfort", "A more comfortable shave"],
      ["simple_routine", "Keeping it simple"],
    ],
  },
  frustration: {
    label: "What bothers you most about skincare?",
    options: [
      ["confusing", "It is confusing"],
      ["too_expensive", "It costs too much"],
      ["greasy_feel", "Products feel greasy"],
      ["visible_residue", "Products leave a visible residue"],
      ["unused_products", "I buy things I do not use"],
      ["none", "Nothing in particular"],
    ],
  },
  preferred_texture: {
    label: "Which texture do you like?",
    options: [
      ["lightweight", "Light, like a gel"],
      ["medium", "Medium, like a lotion"],
      ["rich", "Rich, like a cream"],
      ["no_preference", "No preference"],
    ],
  },
  fragrance_free: {
    label: "Should everything be fragrance-free?",
    options: [
      ["yes", "Yes, fragrance-free only"],
      ["no", "Fragrance is fine"],
    ],
  },
  routine_time: {
    label: "When will you use it?",
    options: [
      ["morning", "Morning"],
      ["evening", "Evening"],
      ["both", "Both"],
    ],
  },
  shave_frequency: {
    label: "How often do you shave?",
    options: [
      ["never", "I do not shave"],
      ["weekly", "About once a week"],
      ["most_days", "Most days"],
    ],
  },
  maximum_products: {
    label: "How many products are you willing to use?",
    options: [
      ["1", "One"],
      ["2", "Up to two"],
      ["3", "Up to three"],
    ],
  },
  age_range: {
    label: "How old are you?",
    options: [
      ["18-24", "18 to 24"],
      ["25-34", "25 to 34"],
      ["35-44", "35 to 44"],
      ["45+", "45 or older"],
    ],
  },
};

const STEPS: { title: string; required: SingleName[] }[] = [
  { title: "Your skin", required: ["skin_feel", "primary_goal", "frustration"] },
  { title: "What you like", required: ["preferred_texture", "fragrance_free"] },
  { title: "Your routine", required: ["routine_time", "shave_frequency", "maximum_products"] },
  { title: "Your budget", required: ["age_range"] },
];

const OWNED: [string, string][] = [
  ["cleanser", "Cleanser"],
  ["moisturizer", "Moisturizer"],
  ["serum", "Serum"],
  ["shave", "Shave gel or cream"],
];

export function Assessment({ options }: { options: Options }) {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState<Answers>({
    excluded_groups: [],
    excluded_ingredients: [],
    owned_categories: [],
    budget: "50",
  });
  const [search, setSearch] = useState("");
  const { pending, error, submit } = useSubmit();
  const heading = useRef<HTMLHeadingElement>(null);
  const started = useRef(0);

  useEffect(() => {
    started.current = Date.now();
    track("assessment_started");
  }, []);

  const current = STEPS[step]!;
  const last = step === STEPS.length - 1;

  function goTo(next: number) {
    setStep(next);
    requestAnimationFrame(() => {
      heading.current?.focus();
      window.scrollTo({ top: 0 });
    });
  }

  function toggle(name: "excluded_groups" | "excluded_ingredients" | "owned_categories", value: string) {
    setAnswers((a) => ({
      ...a,
      [name]: a[name].includes(value) ? a[name].filter((v) => v !== value) : [...a[name], value],
    }));
  }

  async function finish() {
    const { access_token, recommendation } = await request<{
      access_token: string;
      recommendation: Recommendation;
    }>("/api/v1/assessments", {
      headers: await authHeaders(),
      body: {
        ...answers,
        fragrance_free: answers.fragrance_free === "yes",
        maximum_products: Number(answers.maximum_products),
        budget: Number(answers.budget),
        is_adult: true,
        service_consent: true,
        referral_code: referralCode(),
      },
    });
    track("assessment_completed", {
      duration_seconds: Math.round((Date.now() - started.current) / 1000),
    });
    addRoutine({
      id: recommendation.assessment_id,
      token: access_token,
      created: recommendation.created_at,
    });
    router.push("/results");
  }

  const single = (name: SingleName) => (
    <fieldset key={name}>
      <legend className="mb-3 text-lg font-semibold">{SINGLE[name].label}</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {SINGLE[name].options.map(([value, label]) => (
          <label key={value} className="choice">
            <input
              type="radio"
              name={name}
              value={value}
              required
              checked={answers[name] === value}
              onChange={() => setAnswers((a) => ({ ...a, [name]: value }))}
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );

  const term = search.trim().toLowerCase();
  const matches = term
    ? options.ingredients
        .filter(
          (i) =>
            !answers.excluded_ingredients.includes(i.slug) &&
            [i.name, ...i.aliases].some((n) => n.toLowerCase().includes(term)),
        )
        .slice(0, 6)
    : [];
  const nameOf = (slug: string) => options.ingredients.find((i) => i.slug === slug)?.name ?? slug;

  return (
    <form
      className="page max-w-3xl space-y-10"
      onSubmit={(event) => {
        event.preventDefault();
        if (last) submit(finish);
        else goTo(step + 1);
      }}
    >
      <div>
        <p className="text-sm text-muted">Step {step + 1} of {STEPS.length}</p>
        <div aria-hidden className="mt-2 flex gap-1.5">
          {STEPS.map((s, index) => (
            <span
              key={s.title}
              className={`h-1.5 flex-1 rounded-full ${index <= step ? "bg-bottle" : "bg-line"}`}
            />
          ))}
        </div>
        <h1 ref={heading} tabIndex={-1} className="mt-6 !text-3xl outline-none">{current.title}</h1>
      </div>

      {current.required.map(single)}

      {step === 1 && (
        <fieldset>
          <legend className="text-lg font-semibold">Anything to avoid?</legend>
          <p className="mb-3 text-sm text-muted">
            Optional. If you have an allergy, always check the label on the product you receive too.
          </p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {options.ingredient_groups
              .filter((group) => group !== "fragrance")
              .map((group) => (
                <label key={group} className="choice">
                  <input
                    type="checkbox"
                    checked={answers.excluded_groups.includes(group)}
                    onChange={() => toggle("excluded_groups", group)}
                  />
                  {words(group)}
                </label>
              ))}
          </div>
          <label htmlFor="ingredient" className="mt-5 mb-1 block font-medium">
            Search for a specific ingredient
          </label>
          <input
            id="ingredient"
            className="field"
            value={search}
            autoComplete="off"
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && e.preventDefault()}
          />
          <div aria-live="polite">
            {term && matches.length === 0 && (
              <p className="mt-2 text-sm">
                No match. We can only filter ingredients in our list, so check product labels for this one.
              </p>
            )}
            <div className="mt-2 flex flex-wrap gap-2">
              {matches.map((i) => (
                <button
                  key={i.slug}
                  type="button"
                  className="button button-quiet button-small"
                  onClick={() => {
                    toggle("excluded_ingredients", i.slug);
                    setSearch("");
                  }}
                >
                  Avoid {i.name}
                </button>
              ))}
            </div>
            {answers.excluded_ingredients.length > 0 && (
              <ul className="mt-3 flex flex-wrap gap-2">
                {answers.excluded_ingredients.map((slug) => (
                  <li key={slug}>
                    <button
                      type="button"
                      className="button button-small"
                      aria-label={`Stop avoiding ${nameOf(slug)}`}
                      onClick={() => toggle("excluded_ingredients", slug)}
                    >
                      {nameOf(slug)} <span aria-hidden className="ml-2">×</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </fieldset>
      )}

      {step === 2 && (
        <fieldset>
          <legend className="text-lg font-semibold">What do you already have and like?</legend>
          <p className="mb-3 text-sm text-muted">Optional. We will not suggest another one.</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {OWNED.map(([value, label]) => (
              <label key={value} className="choice">
                <input
                  type="checkbox"
                  checked={answers.owned_categories.includes(value)}
                  onChange={() => toggle("owned_categories", value)}
                />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
      )}

      {last && (
        <>
          <div>
            <label htmlFor="budget" className="mb-1 block text-lg font-semibold">
              What is the most you want to spend on the whole routine?
            </label>
            <div className="flex items-center gap-2">
              <span aria-hidden>$</span>
              <input
                id="budget"
                type="number"
                inputMode="numeric"
                min={5}
                max={500}
                step={1}
                required
                aria-describedby="budget-help"
                className="field max-w-32"
                value={answers.budget}
                onChange={(e) => setAnswers((a) => ({ ...a, budget: e.target.value }))}
              />
            </div>
            <p id="budget-help" className="mt-1 text-sm text-muted">
              US dollars, before tax and shipping.
            </p>
          </div>
          <label className="flex gap-3">
            <input type="checkbox" required className="mt-1 size-5 accent-bottle" />
            <span>
              I am 18 or older, and I agree to my answers being used to create my routine, as described in
              the <Link href="/privacy" target="_blank" className="link">privacy notice</Link>.
            </span>
          </label>
          <p className="text-sm text-muted">
            If you have a skin condition, a reaction or a prescription, ask a medical professional before
            trying something new.
          </p>
        </>
      )}

      {error && <p role="alert" className="error">{error}</p>}
      <div className="flex gap-3">
        {step > 0 && (
          <button type="button" className="button button-quiet" onClick={() => goTo(step - 1)}>
            Back
          </button>
        )}
        <button className="button" disabled={pending}>
          {last ? (pending ? "Finding your routine…" : "See my routine") : "Continue"}
        </button>
      </div>
    </form>
  );
}
