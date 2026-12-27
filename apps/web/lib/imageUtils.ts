import type { DishImageMap, CuisineImageMap } from "../components/types";

// Deterministic mapping from dish name keywords to image files
const DISH_IMAGE_MAP: DishImageMap = {
  biryani: "biryani",
  dosa: "dosa",
  pizza: "pizza",
  burger: "burger",
  chinese: "chinese",
  dessert: "dessert",
  thali: "thali",
  roll: "rolls",
  chai: "beverages",
  tea: "beverages",
  coffee: "beverages",
};

// Deterministic mapping from cuisine name to image files
const CUISINE_IMAGE_MAP: CuisineImageMap = {
  "south indian": "southindian",
  "north indian": "thali",
  chinese: "chinese",
  biryani: "biryani",
  "street food": "rolls",
  desserts: "dessert",
  healthy: "hero",
  streetfood: "rolls",
};

// Map any dish name to an image file deterministically
export function dishImageFor(dishName: string | null | undefined): string {
  if (!dishName) return "hero";
  const lower = dishName.toLowerCase();
  for (const [keyword, imageFile] of Object.entries(DISH_IMAGE_MAP)) {
    if (lower.includes(keyword)) return imageFile;
  }
  return "hero";
}

// Map any cuisine name to an image file deterministically
export function cuisineImageFor(cuisine: string | null | undefined): string {
  if (!cuisine) return "hero";
  const lower = cuisine.toLowerCase();
  for (const [keyword, imageFile] of Object.entries(CUISINE_IMAGE_MAP)) {
    if (lower.includes(keyword)) return imageFile;
  }
  return "hero";
}

// Full image path for Next.js Image component
export function imagePath(imageKey: string): string {
  return `/images/${imageKey}.webp`;
}

// Get city coordinates for map centering
export function cityCoordsFor(city: string | null | undefined): { lat: number; lng: number } {
  if (!city) return { lat: 12.9716, lng: 77.5946 }; // default Bengaluru
  return {
    bengaluru: { lat: 12.9716, lng: 77.5946 },
    mumbai: { lat: 19.0760, lng: 72.8777 },
    delhi: { lat: 28.7041, lng: 77.1025 },
    hyderabad: { lat: 17.3850, lng: 78.4867 },
    chennai: { lat: 13.0827, lng: 80.2707 },
    pune: { lat: 18.5204, lng: 73.8567 },
  }[city.toLowerCase()] ?? { lat: 12.9716, lng: 77.5946 };
}
