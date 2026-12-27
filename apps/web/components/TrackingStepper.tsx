"use client";

import { ChevronRight, Clock, PackageCheck, Truck } from "lucide-react";
import { ORDER_FLOW, type CartItem, type Order } from "./types";
import LiveTrackingMap from "./LiveTrackingMap";

export default function TrackingStepper({
  order,
  cancelling,
  onCancel,
}: {
  order: Order;
  cancelling: boolean;
  onCancel: () => void;
}) {
  const ORDER_LABELS: Record<string, string> = {
    PLACED: "Order Placed",
    ACCEPTED: "Restaurant Accepted",
    PREPARING: "Preparing Your Order",
    OUT_FOR_DELIVERY: "Out for Delivery",
    DELIVERED: "Delivered",
  };

  const currentIdx = ORDER_FLOW.indexOf(order.status);
  const cancelled = order.status === "CANCELLED";
  const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";
  const orderItemsText =
    order.items && order.items.length > 0
      ? ` · ${order.items.map((i: CartItem) => `${i.name || i.dish_id} ×${i.qty}`).join(", ")}`
      : "";

  return (
    <section
      aria-label="Order tracking"
      className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm dark:border-stone-800 dark:bg-stone-900"
    >
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-base font-bold text-stone-900 dark:text-white">Order #{order.id}</h2>
        <span className="text-sm font-semibold text-orange-700 dark:text-orange-300">₹{order.total}</span>
      </div>
      <p className="mt-0.5 text-xs text-stone-500 dark:text-stone-400">
        Restaurant {order.restaurant_id}{orderItemsText}
      </p>

      {cancelled ? (
        <p role="status" className="mt-3 flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-sm font-semibold text-red-800 dark:bg-red-950/40 dark:text-red-200">
          <ChevronRight className="h-5 w-5 shrink-0" aria-hidden /> This order was cancelled.
        </p>
      ) : (
        <>
          <LiveTrackingMap order={order} />

          <div className="mt-4 flex flex-wrap items-start gap-1 text-sm text-stone-600 dark:text-stone-300">
            {ORDER_FLOW.map((status, i) => (
              <span
                key={status}
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                  i < currentIdx
                    ? "bg-green-100 text-green-800 dark:bg-green-900/50 dark:text-green-200"
                    : i === currentIdx
                    ? "bg-orange-100 text-orange-800 dark:bg-orange-900/50 dark:text-orange-200"
                    : "bg-stone-100 text-stone-600 dark:bg-stone-800 dark:text-stone-300"
                }`}
              >
                {ORDER_LABELS[status]}
              </span>
            ))}
          </div>
        </>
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
