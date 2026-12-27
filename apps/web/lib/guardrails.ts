/**
 * Frontend mirror of the backend guardrails (packages/core/guardrails.py).
 * Used ONLY for UI affordances (disabling Add, badging dishes); the backend
 * re-enforces every rule on add_to_cart / preview_order / place_order.
 */

const ALLOWED_BY_DIET: Record<string, string[]> = {
  veg: ["veg"],
  eggetarian: ["veg", "egg"],
  nonveg: ["veg", "egg", "nonveg"],
};

export function normalizeAllergen(value: string | null | undefined): string {
  return String(value || "").trim().toLowerCase();
}

export function dietAllows(
  vegType: string | null | undefined,
  jainFriendly: boolean | undefined,
  diet: string | null | undefined,
): boolean {
  const d = (diet || "veg").toLowerCase();
  if (d === "jain") return jainFriendly === true;
  const allowed = ALLOWED_BY_DIET[d];
  if (!allowed) return false; // unknown diet: fail closed
  return allowed.includes(String(vegType || "").toLowerCase());
}

export function allergenConflicts(
  dishAllergens: string[] | null | undefined,
  userAllergens: string[] | null | undefined,
): string[] {
  const dish = new Set((dishAllergens || []).map(normalizeAllergen));
  return ((userAllergens || [])
    .map(normalizeAllergen)
    .filter((a) => a && dish.has(a))) as string[];
}

export function dietReason(
  vegType: string | null | undefined,
  jainFriendly: boolean | undefined,
  diet: string | null | undefined,
): string | null {
  const d = (diet || "veg").toLowerCase();
  if (d === "jain" && jainFriendly !== true) return "not Jain-friendly";
  if (d === "veg" && String(vegType || "").toLowerCase() !== "veg")
    return "not vegetarian";
  if (d === "eggetarian" && String(vegType || "").toLowerCase() === "nonveg")
    return "contains non-veg";
  if (!dietAllows(vegType, jainFriendly, diet)) return "incompatible with your diet";
  return null;
}

/** Diet-only check for restaurant previews, where jain_friendly/allergens
 *  are not available from the search endpoint. */
export function basicDietReason(
  vegType: string | null | undefined,
  diet: string | null | undefined,
): { ok: boolean; reasons: string[] } {
  const d = (diet || "veg").toLowerCase();
  const reasons: string[] = [];
  if (d === "veg" && String(vegType || "").toLowerCase() !== "veg")
    reasons.push("not vegetarian");
  if (d === "eggetarian" && String(vegType || "").toLowerCase() === "nonveg")
    reasons.push("contains non-veg");
  if (!dietAllows(vegType, undefined, diet)) reasons.push("incompatible with your diet");
  return { ok: reasons.length === 0, reasons };
}

export function dishCompatibility({
  dish,
  diet,
  userAllergens,
}: {
  dish: {
    veg_type?: string | null;
    jain_friendly?: boolean | undefined;
    allergens?: string[] | null | undefined;
  };
  diet: string | null | undefined;
  userAllergens: string[] | null | undefined;
}): { ok: boolean; reasons: string[] } {
  const reasons: string[] = [];
  const r = dietReason(dish.veg_type, dish.jain_friendly, diet);
  if (r) reasons.push(r);
  const conflicts = allergenConflicts(dish.allergens, userAllergens);
  if (conflicts.length) reasons.push("contains " + conflicts.join(", ") + " you must avoid");
  return { ok: reasons.length === 0, reasons };
}
