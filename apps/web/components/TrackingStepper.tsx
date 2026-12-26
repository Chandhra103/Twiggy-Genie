"use client";

import {
  Check,
  ChefHat,
  ClipboardList,
  PackageCheck,
  Truck,
  XCircle,
} from "lucide-react";
import { ORDER_FLOW, type Order } from "./types";

const STEP_META = [
  { label: "Placed", icon: ClipboardList },
  { label: "Accepted", icon: Check },
  { label: "Preparing", icon: ChefHat },
  { label: "On the way", icon: Truck },
  { label: "Delivered", icon: PackageCheck },
];

export default function TrackingStepper({
  order,
  cancelling,
  onCancel,
}: {
  order: Order;
  cancelling: boolean;
  onCancel: () => void;
}) {
  const currentIdx = ORDER_FLOW.indexOf(order.status);
  const cancelled = order.status === "CANCELLED";
  const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";

  return (
    <section
      aria-label="Order tracking"
      className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm dark:border-stone-800 dark:bg-stone-900"
    >
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-base font-bold text-stone-900 dark:text-white">
          Order #{order.id}
        </h2>
        <span className="text-sm font-semibold text-orange-700 dark:text-orange-300">
          ₹{order.total}
        </span>
      </div>
      <p className="mt-0.5 text-xs text-stone-500 dark:text-stone-400">
        Restaurant {order.restaurant_id}
        {order.items && order.items.length > 0
          ? ` · ${order.items.map((i) => `${i.name || i.dish_id} ×${i.qty}`).join(", ")}`
          : ""}
      </p>

      {cancelled ? (
        <p role="status" className="mt-3 flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-sm font-semibold text-red-800 dark:bg-red-950/40 dark:text-red-200">
          <XCircle className="h-5 w-5 shrink-0" aria-hidden /> This order was cancelled.
        </p>
      ) : (
        <ol className="mt-3 space-y-0" aria-label={`Order status: ${order.status}`}>
          {STEP_META.map((step, i) => {
            const Icon = step.icon;
            const done = i < currentIdx;
            const current = i === currentIdx;
            return (
              <li key={step.label} className="relative flex gap-3 pb-4 last:pb-0">
                {i < STEP_META.length - 1 && (
                  <span
                    aria-hidden
                    className={`absolute left-[17px] top-9 h-[calc(100%-28px)] w-0.5 ${
                      i < currentIdx ? "bg-orange-500" : "bg-stone-200 dark:bg-stone-700"
                    }`}
                  />
                )}
                <span
                  aria-hidden
                  className={`z-10 flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 ${
                    done
                      ? "border-orange-500 bg-orange-500 text-white"
                      : current
                        ? "border-orange-600 bg-orange-50 text-orange-700 dark:bg-stone-800"
                        : "border-stone-200 bg-white text-stone-400 dark:border-stone-700 dark:bg-stone-900"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                </span>
                <span className="pt-1.5">
                  <span
                    className={`block text-sm ${
                      current
                        ? "font-bold text-stone-900 dark:text-white"
                        : done
                          ? "font-medium text-stone-600 dark:text-stone-300"
                          : "text-stone-400 dark:text-stone-500"
                    }`}
                  >
                    {step.label}
                    {current && <span className="sr-only"> (current step)</span>}
                    {done && <span className="sr-only"> (completed)</span>}
                  </span>
                </span>
              </li>
            );
          })}
        </ol>
      )}

      {canCancel && (
        <button
          type="button"
          disabled={cancelling}
          onClick={onCancel}
          className="mt-3 min-h-[44px] w-full rounded-xl border-2 border-red-600 px-4 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:opacity-60 dark:text-red-300 dark:hover:bg-stone-800"
        >
          {cancelling ? "Cancelling…" : "Cancel order"}
        </button>
      )}
    </section>
  );
}
