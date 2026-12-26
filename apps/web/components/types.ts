export type CartItem = {
  dish_id: string;
  name?: string | null;
  veg_type?: string | null;
  qty: number;
  unit_price: number;
  line_total: number;
};

export type Cart = {
  cart_id?: number | null;
  restaurant_id?: string | null;
  status?: string;
  items?: CartItem[];
  total?: number;
  eta_minutes?: number | null;
};

export type Order = {
  id: number;
  status: string;
  total: number;
  restaurant_id: string;
  items?: CartItem[];
  created_at?: string | null;
};

export type PendingPreview = Cart & {
  confirmation_id?: string;
  requires_extra_confirmation?: boolean;
  confirmation_count?: number;
};

export type TraceEntry = {
  id: number;
  name: string;
  argsText: string;
  resultText?: string;
  isError?: boolean;
};

export type UserProfile = {
  name?: string;
  email?: string;
  city?: string;
  diet?: string;
  allergens?: string[];
  budget?: number | null;
  address?: string;
};

export type RestaurantCard = {
  id: string;
  name?: string | null;
  city?: string | null;
  cuisine?: string | null;
  rating?: number | null;
  eta_minutes?: number | null;
  is_open?: boolean;
  dish_preview?: { id: string; name?: string | null; price?: number | null; veg_type?: string | null }[];
};

export type MenuCard = {
  restaurant: {
    id: string;
    name?: string | null;
    cuisine?: string | null;
    city?: string | null;
    rating?: number | null;
    is_open?: boolean;
  };
  dishes: {
    id: string;
    name?: string | null;
    price?: number | null;
    veg_type?: string | null;
    spice_level?: number | null;
    prep_minutes?: number | null;
    allergens?: string[];
  }[];
};

export const ORDER_FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
