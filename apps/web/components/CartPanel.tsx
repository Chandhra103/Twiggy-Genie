"use client";

import Image from "next/image";
import {
  Clock,
  MapPin,
  Minus,
  Plus,
  ShoppingBag,
  Trash2,
} from "lucide-react";
import { dishImageFor, imagePath } from "../lib/imageUtils";
import type { Cart } from "./types";

export default function CartPanel({
  cart,
  restaurantName,
  etaMinutes,
  loading,
  onStep,
  onRemove,
  onReview,
}: {
  cart: Cart | null;
  restaurantName?: string | null;
  etaMinutes?: number | null;
  loading?: boolean;
  onStep: (dishId: string, qty: number) => void;
  onRemove: (dishId: string) => void;
  onReview: () => void;
}) {
  const items = cart?.items || [];
  const total = cart?.total ?? items.reduce((s, i) => s + i.line_total, 0);

  return (
    <section
      aria-label="Shopping cart"
      className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm dark:border-stone-800 dark:bg-stone-900"
    >
      <h2 className="mb-1 flex items-center gap-2 text-base font-bold text-stone-900 dark:text-white">
        <ShoppingBag className="h-5 w-5 text-orange-600" aria-hidden /> Live cart
      </h2>

      {loading ? (
        <div className="space-y-2 py-2" aria-label="Loading cart">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-10 animate-pulse rounded-lg bg-stone-100 dark:bg-stone-800" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="py-6 text-center">
          <ShoppingBag className="mx-auto h-10 w-10 text-stone-300 dark:text-stone-600" aria-hidden />
          <p className="mt-2 text-sm font-medium text-stone-700 dark:text-stone-200">Your cart is empty</p>
          <p className="text-sm text-stone-500 dark:text-stone-400">
            Ask Genie for something tasty, or tap Add on a dish card.
          </p>
        </div>
      ) : (
        <>
          {(restaurantName || cart?.restaurant_id) && (
            <p className="mb-2 flex items-center gap-1.5 text-sm text-stone-500 dark:text-stone-400">
              <MapPin className="h-4 w-4 shrink-0" aria-hidden />
              <span className="truncate">{restaurantName || cart?.restaurant_id}</span>
              {etaMinutes != null && (
                <span className="inline-flex shrink-0 items-center gap-1 font-medium text-stone-700 dark:text-stone-200">
                  <Clock className="h-4 w-4" aria-hidden /> ~{etaMinutes} min
                </span>
              )}
            </p>
          )}
          <ul className="divide-y divide-stone-100 dark:divide-stone-800">
            {items.map((item) => (
              <li key={item.dish_id} className="flex items-center gap-2 py-2.5">
                <Image
                  src={imagePath(dishImageFor(item.name))}
                  alt={item.name || item.dish_id}
                  className="h-10 w-10 shrink-0 rounded-lg object-cover"
                  width={40}
                  height={40}
                  loading="lazy"
                />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold text-stone-900 dark:text-white">
                    {item.name || item.dish_id}
                  </p>
                  <p className="text-xs text-stone-500 dark:text-stone-400">
                    ₹{item.unit_price} each
                  </p>
                </div>
                <div className="flex items-center gap-1" aria-label={`Quantity for ${item.name || item.dish_id}`}>
                  <button
                    type="button"
                    className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg bg-stone-100 text-stone-800 hover:bg-orange-100 dark:bg-stone-800 dark:text-white"
                    aria-label={`Decrease quantity of ${item.name || item.dish_id}`}
                    onClick={() => onStep(item.dish_id, Math.max(0, item.qty - 1))}
                  >
                    <Minus className="h-4 w-4" aria-hidden />
                  </button>
                  <span className="w-6 text-center text-sm font-bold" aria-live="polite">{item.qty}</span>
                  <button
                    type="button"
                    className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg bg-stone-100 text-stone-800 hover:bg-orange-100 dark:bg-stone-800 dark:text-white"
                    aria-label={`Increase quantity of ${item.name || item.dish_id}`}
                    onClick={() => onStep(item.dish_id, item.qty + 1)}
                  >
                    <Plus className="h-4 w-4" aria-hidden />
                  </button>
                </div>
                <span className="w-16 shrink-0 text-right text-sm font-semibold text-stone-900 dark:text-white">
                  ₹{item.line_total}
                </span>
                <button
                  type="button"
                  className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-stone-800"
                  aria-label={`Remove ${item.name || item.dish_id} from cart`}
                  onClick={() => onRemove(item.dish_id)}
                >
                  <Trash2 className="h-4 w-4" aria-hidden />
                </button>
              </li>
            ))}
          </ul>

          <dl className="mt-3 space-y-1 border-t border-dashed border-stone-200 pt-3 text-sm dark:border-stone-700">
            <div className="flex justify-between text-stone-600 dark:text-stone-300">
              <dt>Subtotal</dt>
              <dd>₹{total}</dd>
            </div>
            <div className="flex justify-between text-stone-600 dark:text-stone-300">
              <dt>Delivery</dt>
              <dd>Free</dd>
            </div>
            <div className="flex justify-between text-base font-bold text-stone-900 dark:text-white">
              <dt>Total</dt>
              <dd>₹{total}</dd>
            </div>
          </dl>

          <button
            type="button"
            onClick={onReview}
            className="mt-3 min-h-[48px] w-full rounded-xl bg-orange-600 px-4 text-base font-semibold text-white shadow-sm hover:bg-orange-700"
          >
            Review order
          </button>
        </>
      )}
    </section>
  );
}
