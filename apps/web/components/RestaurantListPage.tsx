"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Clock, Filter, Search, Star, UtensilsCrossed } from "lucide-react";
import type { RestaurantCard } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export default function RestaurantListPage({
  token,
  onAdd,
  profile,
}: {
  token: string;
  onAdd: (dishId: string, name?: string | null) => void;
  profile: { diet?: string; allergens?: string[] } | null;
}) {
  const [restaurants, setRestaurants] = useState<RestaurantCard[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState({
    city: "",
    cuisine: "",
    vegOnly: false,
    minRating: 0,
    maxEta: 60,
  });
  const [searchQuery, setSearchQuery] = useState("");

  useEffect(() => {
    if (!token) return;
    (async () => {
      try {
        const params = new URLSearchParams();
        if (filters.city) params.set("city", filters.city);
        if (filters.cuisine) params.set("cuisine", filters.cuisine);
        if (filters.vegOnly) params.set("veg", "true");
        if (filters.minRating > 0) params.set("min_rating", filters.minRating.toString());
        if (filters.maxEta) params.set("max_eta", filters.maxEta.toString());

        const res = await fetch(`${API_BASE}/restaurants?${params}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.ok) {
          const data = await res.json();
          setRestaurants(Array.isArray(data) ? data : []);
        } else {
          setError(`Failed to load restaurants (${res.status})`);
        }
      } catch (e: any) {
        setError(e.message || "Failed to load restaurants");
      } finally {
        setLoading(false);
      }
    })();
  }, [token, filters.city, filters.cuisine, filters.vegOnly, filters.minRating, filters.maxEta]);

  const filteredRestaurants = useMemo(() => {
    return restaurants.filter((r) => {
      const q = searchQuery.toLowerCase();
      const matchesQuery =
        !q ||
        r.name?.toLowerCase().includes(q) ||
        r.cuisine?.toLowerCase().includes(q) ||
        r.city?.toLowerCase().includes(q);
      return matchesQuery;
    });
  }, [restaurants, searchQuery]);

  return (
    <section className="flex flex-col h-full min-h-0">
      <div className="flex items-baseline justify-between gap-2 mb-3">
        <h1 className="text-xl font-bold text-stone-900 dark:text-white">Restaurants</h1>
      </div>

      {/* Search bar */}
      <div className="relative mb-3">
        <Search className="h-5 w-5 shrink-0 text-stone-500 dark:text-stone-400 absolute left-3 top-1/2 -translate-y-1/2" />
        <input
          type="text"
          placeholder="Search restaurants, cuisine, dishes…"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="w-full min-h-[44px] pl-10 pr-4 py-2 rounded-lg border border-stone-300 text-base text-stone-900 placeholder:text-stone-400 dark:border-stone-700 dark:bg-stone-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-orange-500"
        />
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-2 mb-3">
        <button
          type="button"
          onClick={() => setFilters((f) => ({ ...f, vegOnly: !f.vegOnly }))}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition-colors ${
            filters.vegOnly
              ? "bg-green-100 text-green-800 dark:bg-green-900/50 dark:text-green-200"
              : "bg-stone-100 text-stone-700 dark:bg-stone-800 dark:text-stone-200"
          }`}
        >
          <Filter className="h-4 w-4" aria-hidden /> Veg only
        </button>
        <button
          type="button"
          onClick={() => setFilters((f) => ({ ...f, minRating: f.minRating === 4 ? 0 : 4 }))}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition-colors ${
            filters.minRating >= 4
              ? "bg-star-100 text-star-800 dark:bg-star-900/50 dark:text-star-200"
              : "bg-stone-100 text-stone-700 dark:bg-stone-800 dark:text-stone-200"
          }`}
        >
          <Star className="h-4 w-4 fill-amber-400 text-amber-400" aria-hidden /> 4STAR+
        </button>
        <button
          type="button"
          onClick={() => setFilters((f) => ({ ...f, maxEta: f.maxEta === 30 ? 60 : 30 }))}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition-colors ${
            filters.maxEta === 30
              ? "bg-blue-100 text-blue-800 dark:bg-blue-900/50 dark:text-blue-200"
              : "bg-stone-100 text-stone-700 dark:bg-stone-800 dark:text-stone-200"
          }`}
        >
          <Clock className="h-4 w-4" aria-hidden />
          ETA &lt; {filters.maxEta} min
        </button>
      </div>

      {loading ? (
        <div className="flex-1 flex items-center justify-center">
          <div className="flex flex-col items-center gap-3">
            <UtensilsCrossed className="h-8 w-8 animate-spin text-orange-600" aria-hidden />
            <p className="text-sm text-stone-600 dark:text-stone-400">Loading restaurants…</p>
          </div>
        </div>
      ) : error ? (
        <div className="flex-1 flex items-center justify-center p-6">
          <div className="text-center">
            <p className="text-sm font-semibold text-red-700 dark:text-red-400 mb-1">{error}</p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 px-4 text-base font-semibold text-white shadow-sm hover:bg-orange-700"
            >
              <Clock className="h-4 w-4" aria-hidden /> Retry
            </button>
          </div>
        </div>
      ) : filteredRestaurants.length === 0 ? (
        <div className="flex-1 flex items-center justify-center p-8">
          <div className="text-center">
            <UtensilsCrossed className="h-12 w-12 text-stone-300 dark:text-stone-600 mx-auto mb-3" aria-hidden />
            <h3 className="text-lg font-bold text-stone-900 dark:text-white">No restaurants found</h3>
            <p className="text-sm text-stone-600 dark:text-stone-400 mt-1">
              Try adjusting your search or filters.
            </p>
          </div>
        </div>
      ) : (
        <ul className="divide-y divide-stone-100 dark:divide-stone-800">
          {filteredRestaurants.map((r) => (
            <li key={r.id} className="rounded-xl border border-orange-100 bg-white p-3 shadow-sm dark:border-stone-800 dark:bg-stone-900">
              <div className="flex items-start gap-3">
                <ImagePlaceholder restaurantName={r.name ?? undefined} />
                <div className="flex-1">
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
                </div>
              </div>
              <div className="mt-2 space-y-1">
                {(r.dish_preview || []).map((d) => (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => onAdd(d.id, d.name)}
                    className="w-full flex items-center gap-2 rounded-lg border border-stone-200 bg-white px-3 py-2 text-sm hover:bg-stone-50 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100 dark:hover:bg-stone-800"
                  >
                    <span className="min-w-0 flex-1 truncate text-stone-900 dark:text-white">
                      {d.name || d.id}
                    </span>
                    <span className="font-semibold text-stone-900 dark:text-white">₹{d.price}</span>
                  </button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ImagePlaceholder({ restaurantName }: { restaurantName?: string }) {
  return (
    <div className="flex h-24 w-24 shrink-0 items-center justify-center rounded-xl bg-orange-100 text-orange-700 dark:bg-stone-800 dark:text-orange-700" aria-hidden>
      <UtensilsCrossed className="h-8 w-8 opacity-80" />
    </div>
  );
}
