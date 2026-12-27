"use client";

import Image from "next/image";
import { Clock, Flame, Plus, Star, UtensilsCrossed } from "lucide-react";
import { dishCompatibility, basicDietReason } from "../lib/guardrails";
import { dishImageFor, cuisineImageFor, imagePath } from "../lib/imageUtils";
import type { MenuCard, RestaurantCard, UserProfile } from "./types";

export function VegDot({ vegType }: { vegType?: string | null }) {
  if (vegType === "veg")
    return (
      <span
        role="img"
        aria-label="Vegetarian"
        className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] border-2 border-green-700 bg-white"
      >
        <span className="h-1.5 w-1.5 rounded-full bg-green-700" />
      </span>
    );
  if (vegType === "egg")
    return (
      <span
        role="img"
        aria-label="Contains egg"
        className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] border-2 border-amber-600 bg-white"
      >
        <span className="h-1.5 w-1.5 rounded-full bg-amber-600" />
      </span>
    );
  return (
    <span
      role="img"
      aria-label="Non-vegetarian"
      className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] border-2 border-red-700 bg-white"
    >
      <span className="h-1.5 w-1.5 rounded-full bg-red-700" />
    </span>
  );
}

function SpiceLevel({ level }: { level?: number | null }) {
  if (level == null) return null;
  return (
    <span className="inline-flex items-center gap-0.5" aria-label={`Spice level ${level} of 5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Flame
          key={i}
          className={`h-3.5 w-3.5 ${i <= level ? "text-red-500" : "text-stone-300 dark:text-stone-600"}`}
          aria-hidden
        />
      ))}
    </span>
  );
}

function ImagePlaceholder({
  className,
  restaurantName,
}: {
  className?: string;
  restaurantName?: string | null;
}) {
  return (
    <div
      className={`flex h-20 w-24 shrink-0 items-center justify-center rounded-xl bg-orange-100 text-orange-600 dark:bg-stone-800 dark:text-orange-700 ${className}`}
      aria-hidden
    >
      <UtensilsCrossed className="h-8 w-8 opacity-80" />
    </div>
  );
}

export function RestaurantCards({
  results,
  onAdd,
  profile,
}: {
  results: RestaurantCard[];
  onAdd: (dishId: string, name?: string | null) => void;
  profile: UserProfile | null;
}) {
  if (!results.length) return null;
  return (
    <section aria-label="Restaurants Genie found" className="animate-fade-slide">
      <h3 className="mb-2 px-1 text-sm font-bold text-stone-800 dark:text-stone-100">
        Restaurants Genie found
      </h3>
      <div className="no-scrollbar -mx-1 flex snap-x snap-mandatory gap-3 overflow-x-auto px-1 pb-1">
        {results.slice(0, 6).map((r) => {
          const imgSrc = imagePath(cuisineImageFor(r.cuisine));
          return (
            <article
              key={r.id}
              className="w-[260px] shrink-0 snap-start rounded-2xl border border-orange-100 bg-white shadow-sm dark:border-stone-800 dark:bg-stone-900"
            >
              <Image
                src={imgSrc}
                alt={`${r.cuisine} restaurant`}
                className="h-20 w-full rounded-t-2xl object-cover"
                placeholder="blur"
                blurDataURL="data:image/webp;base64,UklGRh4AAABXRUJQVlA4TIL3AAAA4gCdASpAAIALAP0AK7SLmRtMeFkAAIAKAAAAPmUzlWIIUDR0IRNAMADR0MBAXxTK4AA8o7OQBoh1p8E0KQmKOt2YXLQZljTzA+NdpPJnbyiDBNkib+bEd3dl4tmP38OAMTLfYHggazd+Jd8oVZvCiBTr0p6WK1gDGdgkH3KAGYQNVLFfb6xWZA/vZuMcIYAA="
                width={800}
                height={533}
                loading="lazy"
              />
              <div className="p-3">
                <div className="flex items-start justify-between gap-2">
                  <h4 className="text-sm font-bold leading-snug text-stone-900 dark:text-white">
                    {r.name || r.id}
                  </h4>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-bold ${
                      r.is_open
                        ? "bg-green-100 text-green-800 dark:bg-green-900/50 dark:text-green-200"
                        : "bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-200"
                    }`}
                  >
                    {r.is_open ? "Open" : "Closed"}
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-stone-500 dark:text-stone-400">
                  {[r.cuisine, r.city].filter(Boolean).join(" · ")}
                </p>
                <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-stone-600 dark:text-stone-300">
                  {r.rating != null && (
                    <span className="inline-flex items-center gap-1 font-semibold">
                      <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" aria-hidden /> {r.rating}
                    </span>
                  )}
                  {r.eta_minutes != null && (
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" aria-hidden /> ~{r.eta_minutes} min
                    </span>
                  )}
                </p>
                {(r.dish_preview || []).length > 0 && (
                  <ul className="mt-2 space-y-1.5 border-t border-dashed border-stone-200 pt-2 dark:border-stone-700">
                    {(r.dish_preview || [])
                      .filter((d) => basicDietReason(d.veg_type, profile?.diet) == null)
                      .map((d) => {
                        const compatible = basicDietReason(d.veg_type, profile?.diet);
                        return (
                          <li key={d.id} className="flex items-center gap-1.5 text-xs">
                            <VegDot vegType={d.veg_type} />
                            <span className="min-w-0 flex-1 truncate text-stone-700 dark:text-stone-200">
                              {d.name || d.id}
                            </span>
                            <span className="font-semibold text-stone-900 dark:text-white">₹{d.price}</span>
                            {compatible.ok ? null : (
                              <span
                                className="ml-1 inline-flex items-center gap-1 rounded-[3px] border border-red-500 px-1.5 py-0.5 text-[10px] font-bold text-red-700 bg-red-50 dark:border-red-400 dark:text-red-400 dark:bg-red-950/40"
                                title={compatible.reasons.join("; ")}
                              >
                                {compatible.reasons.join("; ")}
                              </span>
                            )}
                            <button
                              type="button"
                              disabled={r.is_open === false || !compatible.ok}
                              onClick={() => onAdd(d.id, d.name)}
                              aria-label={
                                compatible.ok
                                  ? `Add ${d.name || d.id} to cart`
                                  : `Cannot add ${d.name || d.id}: ${compatible.reasons.join("; ")}`
                              }
                              className="flex min-h-[36px] min-w-[44px] items-center justify-center gap-0.5 rounded-lg px-2 text-xs font-bold text-white"
                              style={{
                                backgroundColor:
                                  compatible.ok && r.is_open !== false ? "#ea580c" : "#9ca3af",
                              }}
                            >
                              <Plus className="h-3.5 w-3.5" aria-hidden /> Add
                            </button>
                          </li>
                        );
                      })}
                  </ul>
                )}
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}

export function DishCards({
  menu,
  onAdd,
  profile,
}: {
  menu: MenuCard;
  onAdd: (dishId: string, name?: string | null) => void;
  profile: UserProfile | null;
}) {
  const dishes = menu.dishes.slice(0, 6);
  if (!dishes.length) return null;
  const r = menu.restaurant;
  return (
    <section aria-label={`Dishes from ${r.name || r.id}`} className="animate-fade-slide">
      <h3 className="mb-2 px-1 text-sm font-bold text-stone-800 dark:text-stone-100">
        From {r.name || r.id}
        {r.cuisine ? <span className="font-normal text-stone-500"> · {r.cuisine}</span> : null}
      </h3>
      <div className="grid gap-2 sm:grid-cols-2">
        {dishes.map((d) => {
          const compat = dishCompatibility({
            dish: d,
            diet: profile?.diet,
            userAllergens: profile?.allergens,
          });
          return (
            <article
              key={d.id}
              className="flex items-center gap-2.5 rounded-2xl border border-orange-100 bg-white p-3 shadow-sm dark:border-stone-800 dark:bg-stone-900"
            >
              <Image
                src={imagePath(dishImageFor(d.name))}
                alt={d.name || d.id}
                className="h-12 w-12 shrink-0 rounded-xl bg-orange-100 text-orange-700 dark:bg-stone-800 object-cover object-center"
                placeholder="blur"
                blurDataURL="data:image/webp;base64,UklGRh4AAABXRUJQVlA4TIL3AAAA4gCdASpAAIALAP0AK7SLmRtMeFkAAIAKAAAAPmUzlWIIUDR0IRNAMADR0MBAXxTK4AA8o7OQBoh1p8E0KQmKOt2YXLQZljTzA+NdpPJnbyiDBNkib+bEd3dl4tmP38OAMTLfYHggazd+Jd8oVZvCiBTr0p6WK1gDGdgkH3KAGYQNVLFfb6xWZA/vZuMcIYAA="
                width={12}
                height={12}
                loading="lazy"
              />
              <div className="min-w-0 flex-1">
                <p className="flex items-center gap-1.5 text-sm font-semibold text-stone-900 dark:text-white">
                  <VegDot vegType={d.veg_type} />
                  <span className="truncate">{d.name || d.id}</span>
                  {(() => {
                    const compat = dishCompatibility({
                      dish: d,
                      diet: profile?.diet,
                      userAllergens: profile?.allergens,
                    });
                    if (!compat.ok) {
                      return (
                        <span
                          className="ml-1 inline-flex items-center gap-1 rounded-[3px] border border-red-500 px-1.5 py-0.5 text-[10px] font-bold text-red-700 bg-red-50 dark:border-red-400 dark:text-red-400 dark:bg-red-950/40"
                          title={compat.reasons.join("; ")}
                        >
                          {compat.reasons.join("; ")}
                        </span>
                      );
                    }
                    return null;
                  })()}
                </p>
                <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-stone-500 dark:text-stone-400">
                  <span className="font-bold text-stone-800 dark:text-stone-100">₹{d.price}</span>
                  <SpiceLevel level={d.spice_level} />
                  {d.prep_minutes != null && (
                    <span className="inline-flex items-center gap-0.5">
                      <Clock className="h-3 w-3" aria-hidden /> {d.prep_minutes} min
                    </span>
                  )}
                </p>
              </div>
              <button
                type="button"
                disabled={r.is_open === false || !compat.ok}
                onClick={() => onAdd(d.id, d.name)}
                aria-label={
                  compat.ok
                    ? `Add ${d.name || d.id} to cart`
                    : `Cannot add ${d.name || d.id}: ${compat.reasons.join("; ")}`
                }
                className="flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center gap-0.5 rounded-lg px-2.5 text-sm font-bold text-white"
                style={{
                  backgroundColor: compat.ok && r.is_open !== false ? "#ea580c" : "#9ca3af",
                }}
              >
                <Plus className="h-4 w-4" aria-hidden /> Add
              </button>
            </article>
          );
        })}
      </div>
    </section>
  );
}
