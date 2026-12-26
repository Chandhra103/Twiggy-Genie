"use client";

import { FormEvent, useState } from "react";
import { ChefHat, FlaskConical, Loader2, LogIn, UserPlus } from "lucide-react";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS = ["veg", "jain", "eggetarian", "nonveg"] as const;
const ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];

type Mode = "login" | "signup";

export type SignupForm = {
  name: string;
  email: string;
  password: string;
  city: string;
  diet: string;
  allergens: string[];
  budget: string;
};

export default function AuthCard({
  busy,
  serverError,
  onLogin,
  onSignup,
  onTestProfile,
}: {
  busy: boolean;
  serverError: string | null;
  onLogin: (email: string, password: string) => void;
  onSignup: (form: SignupForm) => void;
  onTestProfile: () => void;
}) {
  const [mode, setMode] = useState<Mode>("signup");
  const [form, setForm] = useState<SignupForm>({
    name: "",
    email: "",
    password: "",
    city: "Bengaluru",
    diet: "veg",
    allergens: [],
    budget: "",
  });
  const [errors, setErrors] = useState<Partial<Record<keyof SignupForm, string>>>({});

  function set(key: keyof SignupForm, value: string) {
    setForm((f) => ({ ...f, [key]: value }));
    setErrors((e) => ({ ...e, [key]: undefined }));
  }

  function toggleAllergen(a: string) {
    setForm((f) => ({
      ...f,
      allergens: f.allergens.includes(a)
        ? f.allergens.filter((x) => x !== a)
        : [...f.allergens, a],
    }));
  }

  function validate(): boolean {
    const next: Partial<Record<keyof SignupForm, string>> = {};
    if (mode === "signup" && !form.name.trim()) next.name = "Please enter your name.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim()))
      next.email = "Please enter a valid email address.";
    if (form.password.length < 6) next.password = "Password must be at least 6 characters.";
    if (form.budget !== "" && (Number.isNaN(Number(form.budget)) || Number(form.budget) < 0))
      next.budget = "Budget must be 0 or more.";
    setErrors(next);
    return Object.keys(next).length === 0;
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!validate()) return;
    if (mode === "signup") onSignup(form);
    else onLogin(form.email.trim(), form.password);
  }

  const inputCls =
    "min-h-[44px] w-full rounded-lg border border-stone-300 px-3 py-2 text-base text-stone-900 placeholder:text-stone-400 dark:border-stone-700 dark:bg-stone-900 dark:text-white";
  const labelCls = "mb-1 block text-sm font-medium text-stone-700 dark:text-stone-200";
  const errCls = "mt-1 text-sm text-red-600 dark:text-red-400";
  const tabCls = (m: Mode) =>
    `min-h-[44px] flex-1 rounded-lg text-sm font-semibold ${
      mode === m
        ? "bg-orange-600 text-white"
        : "bg-orange-50 text-orange-900 hover:bg-orange-100 dark:bg-stone-800 dark:text-orange-100"
    }`;

  return (
    <section
      aria-labelledby="auth-title"
      className="w-full max-w-md rounded-2xl border border-orange-100 bg-white p-6 shadow-lg dark:border-stone-800 dark:bg-stone-900"
    >
      <div className="mb-1 flex items-center gap-2">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-orange-600 text-white" aria-hidden>
          <ChefHat className="h-6 w-6" />
        </span>
        <h2 id="auth-title" className="text-xl font-bold text-stone-900 dark:text-white">
          Welcome to Twiggy Genie
        </h2>
      </div>
      <p className="mb-4 text-sm text-stone-600 dark:text-stone-300">
        Order food by chatting — Genie searches, builds your cart, previews it,
        and only orders after your confirmation.
      </p>

      <div className="mb-4 flex gap-2" role="tablist" aria-label="Sign in or sign up">
        <button type="button" role="tab" aria-selected={mode === "signup"} className={tabCls("signup")} onClick={() => setMode("signup")}>
          Sign up
        </button>
        <button type="button" role="tab" aria-selected={mode === "login"} className={tabCls("login")} onClick={() => setMode("login")}>
          Log in
        </button>
      </div>

      <form onSubmit={submit} noValidate className="space-y-3">
        {mode === "signup" && (
          <div>
            <label htmlFor="auth-name" className={labelCls}>Name</label>
            <input id="auth-name" className={inputCls} placeholder="Your name" value={form.name}
              onChange={(e) => set("name", e.target.value)} autoComplete="name" />
            {errors.name && <p className={errCls} role="alert">{errors.name}</p>}
          </div>
        )}
        <div>
          <label htmlFor="auth-email" className={labelCls}>Email</label>
          <input id="auth-email" type="email" className={inputCls} placeholder="you@example.com" value={form.email}
            onChange={(e) => set("email", e.target.value)} autoComplete="email" />
          {errors.email && <p className={errCls} role="alert">{errors.email}</p>}
        </div>
        <div>
          <label htmlFor="auth-password" className={labelCls}>Password</label>
          <input id="auth-password" type="password" className={inputCls} placeholder="At least 6 characters" value={form.password}
            onChange={(e) => set("password", e.target.value)} autoComplete={mode === "signup" ? "new-password" : "current-password"} />
          {errors.password && <p className={errCls} role="alert">{errors.password}</p>}
        </div>

        {mode === "signup" && (
          <>
            <div>
              <label htmlFor="auth-city" className={labelCls}>City</label>
              <select id="auth-city" className={inputCls} value={form.city} onChange={(e) => set("city", e.target.value)}>
                <option value="">Select a city</option>
                {CITIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <fieldset>
              <legend className={labelCls}>Diet</legend>
              <div className="flex flex-wrap gap-1.5">
                {DIETS.map((d) => (
                  <button
                    key={d}
                    type="button"
                    aria-pressed={form.diet === d}
                    onClick={() => set("diet", d)}
                    className={`min-h-[44px] rounded-full px-3.5 text-sm font-semibold capitalize ${
                      form.diet === d
                        ? "bg-orange-600 text-white"
                        : "bg-stone-100 text-stone-700 hover:bg-orange-50 dark:bg-stone-800 dark:text-stone-200"
                    }`}
                  >
                    {d === "eggetarian" ? "Eggetarian" : d}
                  </button>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend className={labelCls}>Allergens to avoid</legend>
              <div className="flex flex-wrap gap-1.5">
                {ALLERGENS.map((a) => (
                  <button
                    key={a}
                    type="button"
                    aria-pressed={form.allergens.includes(a)}
                    onClick={() => toggleAllergen(a)}
                    className={`min-h-[44px] rounded-full px-3.5 text-sm font-semibold capitalize ${
                      form.allergens.includes(a)
                        ? "bg-red-600 text-white"
                        : "bg-stone-100 text-stone-700 hover:bg-red-50 dark:bg-stone-800 dark:text-stone-200"
                    }`}
                  >
                    {a.replace(/_/g, " ")}
                  </button>
                ))}
              </div>
            </fieldset>
            <div>
              <label htmlFor="auth-budget" className={labelCls}>Default budget (₹, optional)</label>
              <input id="auth-budget" type="number" min="0" inputMode="numeric" className={inputCls}
                placeholder="e.g. 500" value={form.budget} onChange={(e) => set("budget", e.target.value)} />
              {errors.budget && <p className={errCls} role="alert">{errors.budget}</p>}
            </div>
          </>
        )}

        {serverError && (
          <p className={errCls} role="alert">{serverError}</p>
        )}

        <button
          type="submit"
          disabled={busy}
          className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-orange-600 px-4 text-base font-semibold text-white shadow-sm hover:bg-orange-700 disabled:opacity-60"
        >
          {busy ? <Loader2 className="h-5 w-5 animate-spin" aria-hidden /> : mode === "signup" ? <UserPlus className="h-5 w-5" aria-hidden /> : <LogIn className="h-5 w-5" aria-hidden />}
          {mode === "signup" ? "Create account" : "Log in"}
        </button>
      </form>

      <div className="my-4 flex items-center gap-3 text-xs text-stone-400" aria-hidden>
        <span className="h-px flex-1 bg-stone-200 dark:bg-stone-700" /> or <span className="h-px flex-1 bg-stone-200 dark:bg-stone-700" />
      </div>
      <button
        type="button"
        disabled={busy}
        onClick={onTestProfile}
        className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl border-2 border-orange-600 px-4 text-base font-semibold text-orange-800 hover:bg-orange-50 disabled:opacity-60 dark:text-orange-200 dark:hover:bg-stone-800"
      >
        <FlaskConical className="h-5 w-5" aria-hidden /> Try with a test profile
      </button>
      <p className="mt-2 text-center text-xs text-stone-500 dark:text-stone-400">
        Test profile: vegetarian, no peanuts, Bengaluru, ₹500 budget.
      </p>
    </section>
  );
}
