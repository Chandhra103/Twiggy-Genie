"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChefHat,
  Drumstick,
  Egg,
  Leaf,
  LogOut,
  MapPin,
  Menu,
  X,
} from "lucide-react";
import type { UserProfile } from "./types";

function DietIcon({ diet }: { diet: string }) {
  const cls = "h-3.5 w-3.5";
  if (diet === "jain" || diet === "veg") return <Leaf className={cls} aria-hidden />;
  if (diet === "eggetarian") return <Egg className={cls} aria-hidden />;
  return <Drumstick className={cls} aria-hidden />;
}

export default function TopBar({
  profile,
  hasToken,
  onLogout,
}: {
  profile: UserProfile | null;
  hasToken: boolean;
  onLogout: () => void;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    function onClick(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [menuOpen]);

  const diet = profile?.diet;
  const allergens = profile?.allergens || [];

  return (
    <header className="sticky top-0 z-40 border-b border-orange-100 bg-white/90 backdrop-blur dark:border-stone-800 dark:bg-stone-950/90">
      <div className="mx-auto flex h-16 w-full max-w-[1440px] items-center gap-3 px-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-orange-600 text-white shadow-sm" aria-hidden>
            <ChefHat className="h-6 w-6" />
          </span>
          <div className="leading-tight">
            <p className="whitespace-nowrap text-base font-bold text-stone-900 dark:text-white">Twiggy Genie</p>
            <p className="hidden text-xs text-stone-500 sm:block dark:text-stone-400">
              Order from any AI assistant
            </p>
          </div>
        </div>

        {hasToken && (diet || allergens.length > 0) && (
          <div className="ml-2 flex flex-wrap items-center gap-1.5" aria-label="Your preferences">
            {diet && (
              <span className="inline-flex items-center gap-1 rounded-full bg-green-100 px-2.5 py-1 text-xs font-semibold capitalize text-green-800 dark:bg-green-900/50 dark:text-green-200">
                <DietIcon diet={diet} /> {diet}
              </span>
            )}
            {allergens.map((a) => (
              <span
                key={a}
                className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2.5 py-1 text-xs font-semibold capitalize text-red-800 dark:bg-red-900/50 dark:text-red-200"
              >
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden /> No {a.replace(/_/g, " ")}
              </span>
            ))}
          </div>
        )}

        <div className="ml-auto" ref={menuRef}>
          {hasToken && (
            <div className="relative">
              <button
                type="button"
                className="inline-flex min-h-[44px] items-center gap-1 rounded-lg px-3 text-sm font-medium text-stone-700 hover:bg-orange-50 dark:text-stone-200 dark:hover:bg-stone-800"
                aria-haspopup="menu"
                aria-expanded={menuOpen}
                aria-label="Open account menu"
                onClick={() => setMenuOpen((v) => !v)}
              >
                <Menu className="h-5 w-5" aria-hidden />
                <span className="hidden sm:inline">Menu</span>
                <ChevronDown className="h-4 w-4" aria-hidden />
              </button>
              {menuOpen && (
                <div
                  role="menu"
                  className="absolute right-0 top-[calc(100%+8px)] w-72 rounded-xl border border-orange-100 bg-white p-4 shadow-xl dark:border-stone-800 dark:bg-stone-900"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-stone-900 dark:text-white">
                        {profile?.name || profile?.email || "Signed in"}
                      </p>
                      {profile?.email && profile?.name && (
                        <p className="truncate text-xs text-stone-500 dark:text-stone-400">{profile.email}</p>
                      )}
                      {profile?.city && (
                        <p className="mt-1 flex items-center gap-1 text-xs text-stone-500 dark:text-stone-400">
                          <MapPin className="h-3.5 w-3.5" aria-hidden /> {profile.city}
                        </p>
                      )}
                      {profile?.budget != null && (
                        <p className="text-xs text-stone-500 dark:text-stone-400">Usual budget ₹{profile.budget}</p>
                      )}
                    </div>
                    <button
                      type="button"
                      className="min-h-[44px] min-w-[44px] rounded-lg p-2 text-stone-500 hover:bg-stone-100 dark:hover:bg-stone-800"
                      aria-label="Close menu"
                      onClick={() => setMenuOpen(false)}
                    >
                      <X className="h-5 w-5" aria-hidden />
                    </button>
                  </div>
                  <button
                    type="button"
                    role="menuitem"
                    className="mt-3 inline-flex min-h-[44px] w-full items-center gap-2 rounded-lg bg-orange-50 px-3 text-sm font-semibold text-orange-800 hover:bg-orange-100 dark:bg-stone-800 dark:text-orange-200"
                    onClick={() => {
                      setMenuOpen(false);
                      onLogout();
                    }}
                  >
                    <LogOut className="h-4 w-4" aria-hidden /> Log out
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
