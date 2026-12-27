"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Clock,
  RotateCcw,
  Send,
  ShoppingBag,
  Square,
  User,
  WifiOff,
  X,
} from "lucide-react";
import AuthCard, { type SignupForm } from "../components/AuthCard";
import CartPanel from "../components/CartPanel";
import ConfirmationCard from "../components/ConfirmationCard";
import { DishCards, RestaurantCards } from "../components/Cards";
import OrderHistoryPage from "../components/OrderHistoryPage";
import RestaurantListPage from "../components/RestaurantListPage";
import ToolTrace from "../components/ToolTrace";
import TopBar from "../components/TopBar";
import TrackingStepper from "../components/TrackingStepper";
import type {
  Cart,
  CartItem,
  MenuCard,
  Order,
  PendingPreview,
  RestaurantCard,
  TraceEntry,
  UserProfile,
} from "../components/types";

type Message = { role: "user" | "assistant"; content: string };

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

const QUICK_PROMPTS = [
  "Order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
  "I want a Jain-friendly lunch under 250 in Bengaluru",
  "Show me Biryani places near me",
];

const WELCOME =
  "Hi, I'm Genie. Tell me what you're craving (cuisine, budget, diet, allergens) and I'll build your cart. I'll always show a preview and wait for your yes before ordering.";

type Tab = "chat" | "restaurants" | "orders";

export default function Home() {
  const [token, setToken] = useState("");
  const [authLoading, setAuthLoading] = useState(true);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([
    { role: "assistant", content: WELCOME },
  ]);
  const [input, setInput] = useState("");
  const [trace, setTrace] = useState<TraceEntry[]>([]);
  const [cart, setCart] = useState<Cart | null>(null);
  const [cartLoading, setCartLoading] = useState(false);
  const [order, setOrder] = useState<Order | null>(null);
  const [pendingPreview, setPendingPreview] = useState<PendingPreview | null>(null);
  const [lastEta, setLastEta] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [banner, setBanner] = useState<{ message: string; retryText?: string } | null>(null);
  const [online, setOnline] = useState(true);
  const [cartOpen, setCartOpen] = useState(false);
  const [usualText, setUsualText] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("chat");
  const [searchCards, setSearchCards] = useState<RestaurantCard[]>([]);
  const [menuCard, setMenuCard] = useState<MenuCard | null>(null);
  const [restaurantNames, setRestaurantNames] = useState<Record<string, string>>({});
  const [cancelling, setCancelling] = useState(false);

  const traceSeq = useRef(0);
  const streamingIdx = useRef<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const lastUserTextRef = useRef("");
  const scrollRef = useRef<HTMLDivElement>(null);

  // ---- initial session/profile load ----
  useEffect(() => {
    const saved = window.localStorage.getItem("twiggy_token");
    if (saved) setToken(saved);
    try {
      const savedProfile = window.localStorage.getItem("twiggy_profile");
      if (savedProfile) setProfile(JSON.parse(savedProfile));
    } catch {
      /* ignore malformed stored profile */
    }
    setAuthLoading(false);
  }, []);

  useEffect(() => {
    const onOnline = () => setOnline(true);
    const onOffline = () => setOnline(false);
    setOnline(navigator.onLine);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  // Auto-scroll chat to bottom on new content.
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, trace, pendingPreview]);

  function saveToken(next: string) {
    setToken(next);
    if (next) window.localStorage.setItem("twiggy_token", next);
    else window.localStorage.removeItem("twiggy_token");
  }

  function saveProfile(next: UserProfile | null) {
    setProfile(next);
    if (next) window.localStorage.setItem("twiggy_profile", JSON.stringify(next));
    else window.localStorage.removeItem("twiggy_profile");
  }

  function logout() {
    abortRef.current?.abort();
    saveToken("");
    saveProfile(null);
    setMessages([{ role: "assistant", content: WELCOME }]);
    setTrace([]);
    setCart(null);
    setOrder(null);
    setPendingPreview(null);
    setSearchCards([]);
    setMenuCard(null);
    setUsualText(null);
    setBanner(null);
    setCartOpen(false);
    setTab("chat");
  }

  // On token: load cart + latest order (tracking resumption) + usual.
  useEffect(() => {
    if (!token) return;
    setCartLoading(true);
    (async () => {
      try {
        const cartRes = await fetch(`${API_BASE}/cart`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (cartRes.ok) setCart(await cartRes.json());
      } catch {
        /* ignore */
      } finally {
        setCartLoading(false);
      }
      try {
        const ordersRes = await fetch(`${API_BASE}/orders`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (ordersRes.ok) {
          const orders = await ordersRes.json();
          if (Array.isArray(orders) && orders.length > 0) setOrder(orders[0]);
        }
      } catch {
        /* ignore */
      }
      try {
        const usualRes = await fetch(`${API_BASE}/users/me/usual`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (usualRes.ok) {
          const data = await usualRes.json();
          setUsualText(data?.usual?.suggestion_text || null);
        }
      } catch {
        setUsualText(null);
      }
    })();
  }, [token]);

  // ---- auth handlers ----
  async function apiPostAuth(path: string, body: unknown) {
    const res = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data?.detail || `Request failed (${res.status})`);
    return data;
  }

  async function handleSignup(form: SignupForm) {
    setAuthBusy(true);
    setAuthError(null);
    try {
      const data = await apiPostAuth("/auth/signup", {
        email: form.email.trim(),
        password: form.password,
        city: form.city || undefined,
        diet: form.diet,
        allergens: form.allergens,
        default_budget: form.budget ? Number(form.budget) : undefined,
      });
      saveToken(data.token);
      saveProfile({
        name: form.name.trim(),
        email: form.email.trim(),
        city: form.city || undefined,
        diet: form.diet,
        allergens: form.allergens,
        budget: form.budget ? Number(form.budget) : null,
      });
    } catch (e: any) {
      setAuthError(e.message);
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleLogin(email: string, password: string) {
    setAuthBusy(true);
    setAuthError(null);
    try {
      const data = await apiPostAuth("/auth/login", { email: email.trim(), password });
      saveToken(data.token);
      saveProfile(
        profile && profile.email?.toLowerCase() === email.trim().toLowerCase()
          ? profile
          : { email: email.trim() },
      );
    } catch (e: any) {
      setAuthError(e.message);
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleTestProfile() {
    setAuthBusy(true);
    setAuthError(null);
    try {
      const data = await apiPostAuth("/api/eval/token", {
        diet: "veg",
        allergens: ["peanut"],
        city: "Bengaluru",
        budget: 500,
      });
      saveToken(data.token);
      saveProfile({
        diet: "veg",
        allergens: ["peanut"],
        city: "Bengaluru",
        budget: 500,
      });
    } catch (e: any) {
      setAuthError(e.message);
    } finally {
      setAuthBusy(false);
    }
  }

  // ---- chat streaming ----
  function appendStreamText(delta: string) {
    setStreaming(true);
    setMessages((prev) => {
      const next = [...prev];
      if (streamingIdx.current === null || streamingIdx.current >= next.length) {
        next.push({ role: "assistant", content: delta });
        streamingIdx.current = next.length - 1;
      } else {
        next[streamingIdx.current] = {
          role: "assistant",
          content: next[streamingIdx.current].content + delta,
        };
      }
      return next;
    });
  }

  function rememberRestaurant(id?: string | null, name?: string | null) {
    if (id && name) {
      setRestaurantNames((prev) => (prev[id] === name ? prev : { ...prev, [id]: name }));
    }
  }

  function handleEvent(ev: any) {
    if (ev.type === "text") {
      appendStreamText(ev.delta || "");
    } else if (ev.type === "tool_call") {
      streamingIdx.current = null;
      const id = ++traceSeq.current;
      setTrace((t) => [
        ...t,
        { id, name: ev.name, argsText: JSON.stringify(ev.args ?? {}).slice(0, 300) },
      ]);
    } else if (ev.type === "tool_result") {
      const summary =
        typeof ev.result === "string"
          ? ev.result.slice(0, 500)
          : JSON.stringify(ev.result)?.slice(0, 500);
      setTrace((t) => {
        const next = [...t];
        for (let i = next.length - 1; i >= 0; i--) {
          if (next[i].name === ev.name && next[i].resultText === undefined) {
            next[i] = { ...next[i], resultText: summary, isError: !!ev.isError };
            break;
          }
        }
        return next;
      });
      if (ev.isError) streamingIdx.current = null;
      if (!ev.isError && ev.result && typeof ev.result === "object") {
        if (ev.name === "preview_order") {
          setPendingPreview(ev.result as PendingPreview);
          if (typeof ev.result.eta_minutes === "number") setLastEta(ev.result.eta_minutes);
        }
        if (ev.name === "search_restaurants") {
          const rows = Array.isArray(ev.result) ? ev.result : ev.result.result;
          if (Array.isArray(rows)) {
            setSearchCards(rows as RestaurantCard[]);
            for (const r of rows) rememberRestaurant(r.id, r.name);
          }
        }
        if (ev.name === "get_menu" && ev.result.dishes) {
          setMenuCard(ev.result as MenuCard);
          rememberRestaurant(ev.result.restaurant?.id || ev.result.id, ev.result.restaurant?.name || ev.result.name);
        }
      }
    } else if (ev.type === "cart") {
      setCart(ev.cart);
    } else if (ev.type === "order") {
      setOrder(ev.order);
      rememberRestaurant(ev.order?.restaurant_id, undefined);
      setPendingPreview(null);
      streamingIdx.current = null;
    } else if (ev.type === "error") {
      streamingIdx.current = null;
      const msg: string = ev.message || "Something went wrong. Please try again.";
      setBanner({
        message: msg,
        retryText: /rate limit|busy/i.test(msg) ? lastUserTextRef.current || undefined : undefined,
      });
    }
  }

  async function send(text?: string) {
    const content = (text ?? input).trim();
    if (!content || busy) return;
    if (!token) {
      setBanner({ message: "Please sign in or create a test profile first." });
      return;
    }
    lastUserTextRef.current = content;
    const history = [...messages, { role: "user" as const, content }];
    setMessages(history);
    setInput("");
    setBanner(null);
    setPendingPreview(null);
    setBusy(true);
    setStreaming(false);
    streamingIdx.current = null;
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ messages: history }),
        signal: ctrl.signal,
      });
      if (!res.ok || !res.body) throw new Error(`Chat request failed (${res.status})`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            handleEvent(JSON.parse(line.slice(6)));
          } catch {
            /* ignore partial lines */
          }
        }
      }
    } catch (e: any) {
      if (e?.name !== "AbortError") {
        setBanner({
          message: /rate limit|busy|429/i.test(e.message || "")
            ? "The AI service is busy right now (rate limit). Please wait a few seconds and try again."
            : `Chat error: ${e.message}`,
          retryText: /rate limit|busy|429/i.test(e.message || "") ? content : undefined,
        });
      } else {
        setMessages((m) =>
          streamingIdx.current !== null
            ? m.map((msg, i) => (i === streamingIdx.current ? { ...msg, content: msg.content + "\n\n(stopped)" } : msg))
            : m,
        );
      }
    } finally {
      setBusy(false);
      setStreaming(false);
      streamingIdx.current = null;
      abortRef.current = null;
    }
  }

  function stopGenerating() {
    abortRef.current?.abort();
  }

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    void send();
  }

  // ---- cart actions from cards/panel (same REST path as MCP add_to_cart) ----
  function pushTrace(name: string, argsText: string, resultText: string, isError = false) {
    const id = ++traceSeq.current;
    setTrace((t) => [...t, { id, name, argsText, resultText, isError }]);
  }

  async function addFromCard(dishId: string, name?: string | null) {
    if (!token) {
      setBanner({ message: "Please sign in or create a test profile first." });
      return;
    }
    try {
      const res = await fetch(`${API_BASE}/cart/items`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ dish_id: dishId, qty: 1 }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || `Could not add item (${res.status})`);
      setCart(data);
      pushTrace("add_to_cart", JSON.stringify({ dish_id: dishId, qty: 1 }), `added ${name || dishId} — total ₹${data.total}`);
    } catch (e: any) {
      setBanner({ message: e.message });
      pushTrace("add_to_cart", JSON.stringify({ dish_id: dishId, qty: 1 }), e.message, true);
    }
  }

  async function stepQty(dishId: string, qty: number) {
    try {
      const res = await fetch(`${API_BASE}/cart/items/${dishId}`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ qty }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || `Could not update quantity (${res.status})`);
      setCart(data);
    } catch (e: any) {
      setBanner({ message: e.message });
    }
  }

  async function removeItem(dishId: string) {
    try {
      const res = await fetch(`${API_BASE}/cart/items/${dishId}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || `Could not remove item (${res.status})`);
      setCart(data);
    } catch (e: any) {
      setBanner({ message: e.message });
    }
  }

  async function reviewOrder() {
    if (!token) return;
    try {
      const res = await fetch(`${API_BASE}/cart/preview`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: "{}",
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || `Preview failed (${res.status})`);
      setPendingPreview(data);
      if (typeof data.eta_minutes === "number") setLastEta(data.eta_minutes);
      pushTrace("preview_order", "{}", `total ₹${data.total} — awaiting your confirmation`);
      setCartOpen(false);
      document.getElementById("confirm-card")?.scrollIntoView({ behavior: "smooth", block: "center" });
    } catch (e: any) {
      setBanner({ message: e.message });
    }
  }

  async function cancelOrder() {
    if (!order || !token) return;
    setCancelling(true);
    try {
      const res = await fetch(`${API_BASE}/orders/${order.id}/cancel`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: "{}",
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || `Cancel failed (${res.status})`);
      setOrder(data);
    } catch (e: any) {
      setBanner({ message: e.message });
    } finally {
      setCancelling(false);
    }
  }

  // ---- live tracking stream (G3) ----
  // Auto-reconnects if the stream drops (e.g. the serverless function
  // duration limit cuts a long-lived SSE connection). The server always
  // emits the current status first on (re)connect, so resuming is safe
  // and duplicate statuses are de-duplicated via lastStatus.
  useEffect(() => {
    if (!order?.id || !token) return;
    if (order.status === "DELIVERED" || order.status === "CANCELLED") return;
    const ctrl = new AbortController();
    let lastStatus = order.status;
    (async () => {
      let attempts = 0;
      while (!ctrl.signal.aborted && attempts < 60) {
        try {
          const res = await fetch(`${API_BASE}/orders/${order.id}/events`, {
            headers: { Authorization: `Bearer ${token}` },
            signal: ctrl.signal,
          });
          if (!res.ok || !res.body) throw new Error(`events ${res.status}`);
          const reader = res.body.getReader();
          const decoder = new TextDecoder();
          let buffer = "";
          for (;;) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split("\n");
            buffer = lines.pop() || "";
            for (const line of lines) {
              if (!line.startsWith("data: ")) continue;
              try {
                const ev = JSON.parse(line.slice(6));
                if (ev.type === "order_status" && ev.status && ev.status !== lastStatus) {
                  lastStatus = ev.status;
                  setOrder((prev: Order | null) => (prev ? { ...prev, status: ev.status } : prev));
                  pushTrace("track_order (live)", `order_id=${ev.order_id}`, `status → ${ev.status}`);
                }
              } catch {
                /* ignore partial lines */
              }
            }
          }
          if (lastStatus === "DELIVERED" || lastStatus === "CANCELLED") break;
        } catch {
          if (ctrl.signal.aborted) break;
          /* stream dropped (e.g. function duration limit) — reconnect below */
        }
        attempts += 1;
        if (lastStatus === "DELIVERED" || lastStatus === "CANCELLED") break;
        await new Promise((r) => setTimeout(r, 1000));
      }
    })();
    return () => ctrl.abort();
  }, [order?.id, token]);

  const cartItems = cart?.items || [];
  const cartCount = cartItems.reduce((s: number, i: CartItem) => s + i.qty, 0);
  const cartTotal = cart?.total ?? cartItems.reduce((s: number, i: CartItem) => s + i.line_total, 0);
  const restaurantName = cart?.restaurant_id
    ? restaurantNames[cart.restaurant_id] || cart.restaurant_id
    : null;
  const isEmptyState = messages.length <= 1;

  const cartPanel = (
    <div className="space-y-4">
      <CartPanel
        cart={cart}
        restaurantName={restaurantName}
        etaMinutes={pendingPreview?.eta_minutes ?? lastEta}
        loading={cartLoading}
        onStep={(dishId, qty) => void stepQty(dishId, qty)}
        onRemove={(dishId) => void removeItem(dishId)}
        onReview={() => void reviewOrder()}
      />
      {order && (
        <TrackingStepper order={order} cancelling={cancelling} onCancel={() => void cancelOrder()} />
      )}
    </div>
  );

  return (
    <div className="flex h-dvh flex-col bg-orange-50 text-stone-900 dark:bg-stone-950 dark:text-stone-100">
      <TopBar profile={profile} hasToken={!!token} onLogout={logout} />

      {!online && (
        <div role="alert" className="flex items-center gap-2 bg-red-600 px-4 py-2 text-sm font-medium text-white">
          <WifiOff className="h-4 w-4 shrink-0" aria-hidden />
          You appear to be offline. Reconnect to chat and place orders.
        </div>
      )}
      {banner && (
        <div
          role="alert"
          className="mx-3 mt-2 flex items-center gap-2 rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800 shadow-sm dark:bg-red-950/50 dark:text-red-100"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden />
          <span className="min-w-0 flex-1">{banner.message}</span>
          {banner.retryText && (
            <button
              type="button"
              className="inline-flex min-h-[44px] items-center gap-1 rounded-lg bg-red-600 px-3 text-sm font-semibold text-white"
              onClick={() => void send(banner.retryText)}
            >
              <RotateCcw className="h-4 w-4" aria-hidden /> Retry
            </button>
          )}
          <button
            type="button"
            className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg"
            aria-label="Dismiss message"
            onClick={() => setBanner(null)}
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>
      )}

      {authLoading ? (
        <main className="flex flex-1 items-center justify-center p-4">
          <div className="w-full max-w-md space-y-3" aria-label="Loading">
            <div className="h-40 animate-pulse rounded-2xl bg-orange-100 dark:bg-stone-800" />
            <div className="h-12 animate-pulse rounded-xl bg-orange-100 dark:bg-stone-800" />
            <div className="h-12 animate-pulse rounded-xl bg-orange-100 dark:bg-stone-800" />
          </div>
        </main>
      ) : !token ? (
        <main className="flex flex-1 overflow-y-auto p-4">
          <div className="m-auto w-full max-w-md">
            <AuthCard
              busy={authBusy}
              serverError={authError}
              onLogin={(email, password) => void handleLogin(email, password)}
              onSignup={(form) => void handleSignup(form)}
              onTestProfile={() => void handleTestProfile()}
            />
          </div>
        </main>
      ) : (
        <div className="flex flex-col h-full w-full max-w-[1440px] mx-auto lg:grid lg:grid-cols-[1fr_360px]">
          {/* Top navigation tabs */}
          <nav className="flex w-full bg-white dark:bg-stone-900 border-b border-stone-200 dark:border-stone-700">
            <div className="flex w-full max-w-[1440px] mx-auto px-4">
              <button
                onClick={() => setTab("chat")}
                className={`flex-1 py-3 text-sm font-medium border-b-2 ${
                  tab === "chat"
                    ? "border-orange-600 text-orange-600 dark:text-orange-400"
                    : "text-stone-500 dark:text-stone-400 hover:text-stone-700 dark:hover:text-stone-200"
                }`}
              >
                Chat
              </button>
              <button
                onClick={() => setTab("restaurants")}
                className={`flex-1 py-3 text-sm font-medium border-b-2 ${
                  tab === "restaurants"
                    ? "border-orange-600 text-orange-600 dark:text-orange-400"
                    : "text-stone-500 dark:text-stone-400 hover:text-stone-700 dark:hover:text-stone-200"
                }`}
              >
                Restaurants
              </button>
              <button
                onClick={() => setTab("orders")}
                className={`flex-1 py-3 text-sm font-medium border-b-2 ${
                  tab === "orders"
                    ? "border-orange-600 text-orange-600 dark:text-orange-400"
                    : "text-stone-500 dark:text-stone-400 hover:text-stone-700 dark:hover:text-stone-200"
                }`}
              >
                Orders
              </button>
            </div>
          </nav>

          <div className="flex-1 min-h-0 overflow-y-auto p-4 lg:p-6">
            {tab === "chat" && (
              <div className="flex flex-col h-full">
                <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto px-3 py-4 sm:px-4">
                  {messages.map((m, i) => (
                    <div
                      key={i}
                      className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-base leading-relaxed shadow-sm sm:max-w-[78%] ${
                        m.role === "user"
                          ? "ml-auto bg-orange-600 text-white"
                          : "bg-white text-stone-800 dark:bg-stone-900 dark:text-stone-100"
                      } animate-fade-slide`}
                    >
                      <span className="sr-only">{m.role === "user" ? "You: " : "Genie: "}</span>
                      <span className="whitespace-pre-wrap">{m.content}</span>
                    </div>
                  ))}

                  {busy && !streaming && (
                    <div className="flex items-center gap-1.5 rounded-2xl bg-white px-4 py-3 shadow-sm w-fit dark:bg-stone-900" aria-label="Genie is typing">
                      {[0, 1, 2].map((i) => (
                        <span key={i} className="typing-dot h-2 w-2 rounded-full bg-orange-500" />
                      ))}
                      <span className="ml-1 text-sm text-stone-500 dark:text-stone-400">Genie is working…</span>
                    </div>
                  )}

                  {isEmptyState && (
                    <div className="animate-fade-slide pt-1">
                      <p className="mb-2 px-1 text-sm font-semibold text-stone-600 dark:text-stone-300">Try asking:</p>
                      <div className="flex flex-wrap gap-2">
                        {QUICK_PROMPTS.map((p) => (
                          <button
                            key={p}
                            type="button"
                            disabled={busy}
                            onClick={() => void send(p)}
                            className="min-h-[44px] rounded-full border border-orange-300 bg-white px-3.5 text-sm font-medium text-orange-900 shadow-sm hover:bg-orange-50 disabled:opacity-50 dark:bg-stone-900 dark:text-orange-100"
                          >
                            {p}
                          </button>
                        ))}
                        {usualText && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void send("I'd like my usual, please")}
                            className="min-h-[44px] rounded-full bg-orange-600 px-3.5 text-sm font-semibold text-white shadow-sm hover:bg-orange-700 disabled:opacity-50"
                          >
                            {usualText}
                          </button>
                        )}
                      </div>
                    </div>
                  )}

                  <RestaurantCards
                    results={searchCards}
                    onAdd={(dishId, name) => void addFromCard(dishId, name)}
                    profile={profile}
                  />
                  {menuCard && (
                    <DishCards
                      menu={menuCard}
                      onAdd={(dishId, name) => void addFromCard(dishId, name)}
                      profile={profile}
                    />
                  )}

                  {pendingPreview && (
                    <div id="confirm-card" className="max-w-[560px]">
                      <ConfirmationCard
                        preview={pendingPreview}
                        profile={profile}
                        busy={busy}
                        onYes={() => void send("yes")}
                        onNo={() => void send("No, please do not place this order")}
                        onEdit={() => {
                          setPendingPreview(null);
                          setInput("I'd like to change something: ");
                          document.getElementById("genie-composer")?.focus();
                        }}
                      />
                    </div>
                  )}
                </div>

                <ToolTrace entries={trace} />

                <form
                  onSubmit={onSubmit}
                  className="sticky bottom-0 border-t border-orange-100 bg-white/95 p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur dark:border-stone-800 dark:bg-stone-950/95"
                >
                  <div className="flex items-end gap-2">
                    <label htmlFor="genie-composer" className="sr-only">Message Genie</label>
                    <textarea
                      id="genie-composer"
                      rows={2}
                      placeholder='Try: "order something spicy under 300, no peanuts, I am vegetarian"'
                      value={input}
                      onChange={(e) => setInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          void send();
                        }
                      }}
                      className="min-h-[48px] flex-1 resize-none rounded-xl border border-stone-300 px-3 py-2.5 text-base text-stone-900 placeholder:text-stone-400 dark:border-stone-700 dark:bg-stone-900 dark:text-white"
                    />
                    {busy ? (
                      <button
                        type="button"
                        onClick={stopGenerating}
                        aria-label="Stop generating"
                        className="inline-flex min-h-[48px] items-center gap-1.5 rounded-xl bg-stone-800 px-4 text-sm font-semibold text-white dark:bg-stone-700"
                      >
                        <Square className="h-4 w-4" aria-hidden /> Stop
                      </button>
                    ) : (
                      <button
                        type="submit"
                        aria-label="Send message"
                        className="inline-flex min-h-[48px] items-center gap-1.5 rounded-xl bg-orange-600 px-4 text-base font-semibold text-white shadow-sm hover:bg-orange-700"
                      >
                        <Send className="h-4 w-4" aria-hidden /> <span className="hidden sm:inline">Send</span>
                      </button>
                    )}
                  </div>
                </form>
              </div>
            )}
            {tab === "restaurants" && (
              <RestaurantListPage
                token={token}
                onAdd={(dishId, name) => void addFromCard(dishId, name)}
                profile={profile}
              />
            )}
            {tab === "orders" && (
              <OrderHistoryPage token={token} />
            )}
          </div>

          {/* Right column: cart + tracking */}
          <aside className="hidden min-h-0 overflow-y-auto border-l border-orange-100 p-4 lg:block dark:border-stone-800" aria-label="Cart and tracking">
            {cartPanel}
          </aside>
        </div>
      )}

      {/* Mobile floating cart button + slide-over sheet */}
      {token && (
        <>
          <button
            type="button"
            onClick={() => setCartOpen(true)}
            aria-label={`Open cart, ${cartCount} items, total ₹${cartTotal}`}
            className="fixed bottom-24 right-4 z-40 inline-flex min-h-[52px] items-center gap-2 rounded-full bg-orange-600 px-4 text-sm font-bold text-white shadow-lg hover:bg-orange-700 lg:hidden"
          >
            <ShoppingBag className="h-5 w-5" aria-hidden />
            <span>{cartCount}</span>
            <span aria-hidden>·</span>
            <span>₹{cartTotal}</span>
          </button>
          {cartOpen && (
            <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Cart">
              <button
                type="button"
                aria-label="Close cart"
                className="absolute inset-0 bg-black/50"
                onClick={() => setCartOpen(false)}
              />
              <div className="animate-fade-slide absolute right-0 top-0 h-full w-[88%] max-w-sm overflow-y-auto bg-orange-50 p-3 dark:bg-stone-950">
                <button
                  type="button"
                  aria-label="Close cart"
                  onClick={() => setCartOpen(false)}
                  className="mb-2 ml-auto flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg bg-white shadow-sm dark:bg-stone-900"
                >
                  <X className="h-5 w-5" aria-hidden />
                </button>
                {cartPanel}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
