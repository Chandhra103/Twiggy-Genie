"use client";

import { useEffect, useRef, useState } from "react";
import { cityCoordsFor } from "../lib/imageUtils";
import type { Order } from "./types";

const COURIER_COLOR = "#ea580c";

interface LiveTrackingMapProps {
  order: Order;
  restaurantCoords?: { lat: number; lng: number };
}

export default function LiveTrackingMap({
  order,
  restaurantCoords,
}: LiveTrackingMapProps) {
  const mapRef = useRef<any>(null);
  const [progress, setProgress] = useState(0);

  const userCoords = cityCoordsFor(null);
  const stageIndex = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"].indexOf(order.status);
  const progressValue = stageIndex >= 0 ? stageIndex / 4 : 0;

  useEffect(() => {
    setProgress(progressValue);
  }, [progressValue]);

  const orderItemsText =
    order.items && order.items.length > 0
      ? ` · ${order.items.map((i) => `${i.name || i.dish_id} ×${i.qty}`).join(", ")}`
      : "";

  const restPos: [number, number] = restaurantCoords
    ? [restaurantCoords.lat, restaurantCoords.lng]
    : [cityCoordsFor(null).lat, cityCoordsFor(null).lng];
  const userPos: [number, number] = [userCoords.lat, userCoords.lng];

  const courierPos = useRef<[number, number]>(userPos);

  useEffect(() => {
    if (!mapRef.current) return;
    const p = progressValue;
    let lat: number, lng: number;
    if (p <= 0.5) {
      lat = restPos[0] + (userPos[0] - restPos[0]) * (p / 0.5);
      lng = restPos[1] + (userPos[1] - restPos[1]) * (p / 0.5);
    } else {
      lat = restPos[0] + (userPos[0] - restPos[0]) * ((p - 0.5) / 0.5);
      lng = restPos[1] + (userPos[1] - restPos[1]) * ((p - 0.5) / 0.5);
    }
    courierPos.current = [lat, lng];
  }, [progressValue, restPos, userPos]);

  const statusLabel = {
    PLACED: "Placed at restaurant",
    ACCEPTED: "Restaurant accepted",
    PREPARING: "Preparing your order",
    OUT_FOR_DELIVERY: "Out for delivery",
    DELIVERED: "Delivered",
  }[order.status] || order.status;

  return (
    <section
      aria-label="Order tracking map"
      className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm dark:border-stone-800 dark:bg-stone-900"
    >
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-base font-bold text-stone-900 dark:text-white">Order #{order.id}</h2>
        <span className="text-sm font-semibold text-orange-700 dark:text-orange-300">₹{order.total}</span>
      </div>
      <p className="mt-0.5 text-xs text-stone-500 dark:text-stone-400">
        Restaurant {order.restaurant_id}{orderItemsText}
      </p>

      <div className="mt-3 h-[200px] w-full rounded-lg border border-stone-200 dark:border-stone-700 overflow-hidden">
        <div className="h-full w-full bg-stone-200 dark:bg-stone-800 rounded-lg flex items-center justify-center">
          <span className="text-stone-500 dark:text-stone-400 text-sm">
            Map loading... {order.restaurant_id}
          </span>
        </div>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-stone-600 dark:text-stone-300">
        <span className="flex items-center gap-1">
          <span className="h-2 w-2 rounded-full bg-orange-500" />
          <span>Courier</span>
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2 w-2 rounded-full bg-green-500" />
          <span>Restaurant</span>
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2 w-2 rounded-full bg-blue-500" />
          <span>You</span>
        </span>
      </div>

      <p className="mt-1 text-sm font-medium text-stone-900 dark:text-white">
        {statusLabel}
      </p>
      {order.status === "OUT_FOR_DELIVERY" && (
        <p className="text-xs text-stone-500 dark:text-stone-400">Courier is en route to your address</p>
      )}
      {order.status === "DELIVERED" && (
        <p className="text-xs text-green-600 dark:text-green-400 font-medium">Order delivered successfully!</p>
      )}
    </section>
  );
}
