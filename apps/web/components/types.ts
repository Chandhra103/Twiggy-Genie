export type CartItem = {
  dish_id: string;
  name?: string | null;
  veg_type?: string | null;
  qty: number;
  unit_price: number;
  line_total: number;
  image_url?: string | null;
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
  confirmation_expires_at?: string | null;
  expires_in_seconds?: number;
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
  image_url?: string | null;
};

export type MenuCard = {
  restaurant: {
    id: string;
    name?: string | null;
    cuisine?: string | null;
    city?: string | null;
    rating?: number | null;
    is_open?: boolean;
    image_url?: string | null;
  };
  dishes: {
    id: string;
    name?: string | null;
    price?: number | null;
    veg_type?: string | null;
    spice_level?: number | null;
    prep_minutes?: number | null;
    allergens?: string[];
    image_url?: string | null;
  }[];
};

export const ORDER_FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

export type DishImageMap = Record<string, string>;
export type CuisineImageMap = Record<string, string>;

export interface OrderStatusInfo {
  label: string;
  icon: string;
}

export const ORDER_STATUS_META: Record<string, OrderStatusInfo> = {
  PLACED: { label: "Placed", icon: "clipboard" },
  ACCEPTED: { label: "Accepted", icon: "check-circle" },
  PREPARING: { label: "Preparing", icon: "chef-hat" },
  OUT_FOR_DELIVERY: { label: "On the way", icon: "truck" },
  DELIVERED: { label: "Delivered", icon: "package-check" },
};

export const CITY_COORDINATES: Record<string, { lat: number; lng: number }> = {
  Bengaluru: { lat: 12.9716, lng: 77.5946 },
  Mumbai: { lat: 19.0760, lng: 72.8777 },
  Delhi: { lat: 28.7041, lng: 77.1025 },
  Hyderabad: { lat: 17.3850, lng: 78.4867 },
  Chennai: { lat: 13.0827, lng: 80.2707 },
  Pune: { lat: 18.5204, lng: 73.8567 },
};
