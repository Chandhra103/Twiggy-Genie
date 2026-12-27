"use client";

import { useEffect, useState } from "react";
import { Clock, ShoppingBag } from "lucide-react";
import type { Order } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export default function OrderHistoryPage({ token }: { token: string }) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    (async () => {
      try {
        const res = await fetch(`${API_BASE}/orders`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.ok) {
          const data = await res.json();
          setOrders(Array.isArray(data) ? data : []);
        } else {
          setError(`Failed to load orders (${res.status})`);
        }
      } catch (e: any) {
        setError(e.message || "Failed to load orders");
      } finally {
        setLoading(false);
      }
    })();
  }, [token]);

  return (
    <section className="flex flex-col h-full min-h-0">
      <div className="flex items-baseline justify-between gap-2">
        <h1 className="text-xl font-bold text-stone-900 dark:text-white">My Orders</h1>
      </div>

      {loading ? (
        <div className="flex-1 flex items-center justify-center">
          <div className="flex flex-col items-center gap-3">
            <Clock className="h-8 w-8 animate-spin text-orange-600" aria-hidden />
            <p className="text-sm text-stone-600 dark:text-stone-400">Loading orders…</p>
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
      ) : orders.length === 0 ? (
        <div className="flex-1 flex items-center justify-center p-8">
          <div className="text-center">
            <ShoppingBag className="h-12 w-12 text-stone-300 dark:text-stone-600 mx-auto mb-3" aria-hidden />
            <h3 className="text-lg font-bold text-stone-900 dark:text-white">No orders yet</h3>
            <p className="text-sm text-stone-600 dark:text-stone-400 mt-1">
              Place your first order through Genie and track it here.
            </p>
          </div>
        </div>
      ) : (
        <ul className="divide-y divide-stone-100 dark:divide-stone-800 py-2">
          {orders.map((order) => (
            <li key={order.id} className="p-3 rounded-xl bg-white dark:bg-stone-900 shadow-sm">
              <div className="flex items-start justify-between gap-3">
                <div className="flex-1">
                  <div className="flex items-baseline gap-2">
                    <span className="text-sm font-semibold text-stone-900 dark:text-white">
                      Order #{order.id}
                    </span>
                    <span className="text-xs font-bold text-stone-600 dark:text-stone-400 uppercase">
                      ₹{order.total}
                    </span>
                  </div>
                  <p className="text-xs text-stone-500 dark:text-stone-400 mt-0.5">
                    Restaurant {order.restaurant_id}
                    {order.items && order.items.length > 0
                      ? ` · ${order.items.map((i) => `${i.name || i.dish_id} ×${i.qty}`).join(", ")}`
                      : ""}
                  </p>
                </div>
                <span
                  className={`text-xs font-semibold px-2 py-0.5 rounded-md ${
                    order.status === "DELIVERED"
                      ? "bg-green-100 text-green-800 dark:bg-green-900/50 dark:text-green-200"
                      : order.status === "CANCELLED"
                      ? "bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-200"
                      : "bg-orange-100 text-orange-800 dark:bg-orange-900/50 dark:text-orange-200"
                  }`}
                >
                  {order.status.replace(/_/g, " ")}
                </span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
