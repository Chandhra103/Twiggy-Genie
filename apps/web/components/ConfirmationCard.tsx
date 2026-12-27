"use client";

import Image from "next/image";
import { Clock, MapPin, Pencil, ShieldAlert } from "lucide-react";
import { dishImageFor, imagePath } from "../lib/imageUtils";
import type { PendingPreview, UserProfile } from "./types";

export default function ConfirmationCard({
  preview,
  profile,
  busy,
  onYes,
  onNo,
  onEdit,
}: {
  preview: PendingPreview;
  profile: UserProfile | null;
  busy: boolean;
  onYes: () => void;
  onNo: () => void;
  onEdit: () => void;
}) {
  const items = preview.items || [];
  const total = preview.total ?? items.reduce((s, i) => s + i.line_total, 0);
  const address = profile?.address
    ? profile.address
    : profile?.city
    ? `Deliver to your address in ${profile.city}`
    : "Deliver to your saved address";
  const over = total > 2000;

  return (
    <section
      aria-label="Order confirmation"
      className={`animate-fade-slide rounded-2xl border-2 p-4 shadow-sm ${
        over
          ? "border-red-500 bg-red-50 dark:bg-red-950/30"
          : "border-orange-500 bg-orange-50 dark:bg-stone-900"
      }`}
    >
      <h3 className="text-base font-bold text-stone-900 dark:text-white">Place this order?</h3>

      {over && (
        <p
          role="alert"
          className="mt-2 flex items-start gap-2 rounded-lg bg-red-100 px-3 py-2 text-sm font-semibold text-red-900 dark:bg-red-900/50 dark:text-red-100"
        >
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
          <span>
            Total is over ₹2000 — extra confirmation required.
            {preview.requires_extra_confirmation
              ? " Tapping Yes will ask you to confirm once more."
              : ""}
          </span>
        </p>
      )}

      <ul className="mt-2 divide-y divide-stone-200/70 dark:divide-stone-700">
        {items.map((item) => (
          <li key={item.dish_id} className="flex items-center gap-3 py-2 text-sm">
            <Image
              src={imagePath(dishImageFor(item.name))}
              alt={item.name || item.dish_id}
              className="h-8 w-8 shrink-0 rounded-lg object-cover"
              width={32}
              height={32}
              loading="lazy"
            />
            <span className="text-stone-800 dark:text-stone-100">
              {item.name || item.dish_id} <span className="text-stone-500">× {item.qty}</span>
            </span>
            <span className="font-semibold text-stone-900 dark:text-white">₹{item.line_total}</span>
          </li>
        ))}
      </ul>

      <div className="mt-1 flex justify-between text-base font-bold text-stone-900 dark:text-white">
        <span>Total</span>
        <span>₹{total}</span>
      </div>

      <div className="mt-2 space-y-1 text-sm text-stone-600 dark:text-stone-300">
        <p className="flex items-center gap-1.5">
          <MapPin className="h-4 w-4 shrink-0" aria-hidden /> {address}
        </p>
        {preview.eta_minutes != null && (
          <p className="flex items-center gap-1.5">
            <Clock className="h-4 w-4 shrink-0" aria-hidden /> Estimated delivery in ~{preview.eta_minutes} minutes
          </p>
        )}
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={onYes}
          className="inline-flex min-h-[48px] flex-1 items-center justify-center rounded-xl bg-orange-600 px-4 text-base font-semibold text-white shadow-sm hover:bg-orange-700 disabled:opacity-60"
        >
          {over ? "Yes, confirm" : "Place order"}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={onEdit}
          className="inline-flex min-h-[48px] items-center justify-center gap-1.5 rounded-xl border-2 border-orange-600 bg-white px-4 text-base font-semibold text-orange-800 hover:bg-orange-50 disabled:opacity-60 dark:bg-stone-900 dark:text-orange-200"
        >
          <Pencil className="h-4 w-4" aria-hidden /> Edit
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={onNo}
          className="inline-flex min-h-[48px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 text-base font-semibold text-stone-700 hover:bg-stone-50 disabled:opacity-60 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-200"
        >
          No
        </button>
      </div>
      <p className="mt-2 text-xs text-stone-500 dark:text-stone-400">
        You can also type “yes” in the chat. Nothing is ordered without confirmation.
      </p>
    </section>
  );
}
