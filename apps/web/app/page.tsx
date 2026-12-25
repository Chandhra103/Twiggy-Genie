"use client";

import { FormEvent, useEffect, useRef, useState } from "react";

type Message = { role: "user" | "assistant" | "error"; content: string };
type TraceEntry = {
  id: number;
  name: string;
  argsText: string;
  resultText?: string;
  isError?: boolean;
};
type CartItem = { dish_id: string; name?: string; qty: number; unit_price: number; line_total: number };
type Cart = { cart_id?: number | null; restaurant_id?: string | null; items?: CartItem[]; total?: number };
type Order = { id: number; status: string; total: number; restaurant_id: string };
type PendingPreview = {
  items?: CartItem[];
  total?: number;
  eta_minutes?: number | null;
  restaurant_id?: string | null;
  requires_extra_confirmation?: boolean;
  confirmation_count?: number;
};

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

const QUICK_PROMPTS = [
  "Order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
  "I want a Jain-friendly lunch under 250 in Bengaluru",
  "Show me Biryani places near me",
];

export default function Home() {
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      content:
        "Hi, I'm Genie. Tell me what you're craving (cuisine, budget, diet, allergens) and I'll build your cart. I'll always show a preview and wait for your yes before ordering.",
    },
  ]);
  const [input, setInput] = useState("");
  const [trace, setTrace] = useState<TraceEntry[]>([]);
  const [cart, setCart] = useState<Cart | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [pendingPreview, setPendingPreview] = useState<PendingPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const traceSeq = useRef(0);
  const streamingIdx = useRef<number | null>(null);

  const [usualText, setUsualText] = useState<string | null>(null);

  useEffect(() => {
    const saved = window.localStorage.getItem("twiggy_token");
    if (saved) setToken(saved);
  }, []);

  useEffect(() => {
    if (!token) {
      setUsualText(null);
      return;
    }
    let cancelled = false;
    fetch(`${API_BASE}/users/me/usual`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!cancelled) setUsualText(data?.usual?.suggestion_text || null);
      })
      .catch(() => {
        if (!cancelled) setUsualText(null);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  // Live order tracking (G3): stream status changes into the chat/order card.
  useEffect(() => {
    if (!order?.id || !token) return;
    if (order.status === "DELIVERED" || order.status === "CANCELLED") return;
    const ctrl = new AbortController();
    let lastStatus = order.status;
    (async () => {
      try {
        const res = await fetch(`${API_BASE}/orders/${order.id}/events`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: ctrl.signal,
        });
        if (!res.ok || !res.body) return;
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
                setOrder((prev) => (prev ? { ...prev, status: ev.status } : prev));
                const id = ++traceSeq.current;
                setTrace((t) => [
                  ...t,
                  { id, name: "track_order (live)", argsText: `order_id=${ev.order_id}`, resultText: `status → ${ev.status}`, isError: false },
                ]);
              }
            } catch {
              /* ignore partial lines */
            }
          }
        }
      } catch {
        /* stream aborted or finished */
      }
    })();
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order?.id, token]);

  function saveToken(next: string) {
    setToken(next);
    if (next) window.localStorage.setItem("twiggy_token", next);
    else window.localStorage.removeItem("twiggy_token");
  }

  async function apiPost(path: string, body: unknown) {
    const res = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data?.detail || `Request failed (${res.status})`);
    return data;
  }

  async function handleAuth(mode: "login" | "signup") {
    try {
      const data = await apiPost(mode === "login" ? "/auth/login" : "/auth/signup", {
        email,
        password,
        city: "Bengaluru",
        diet: "veg",
        allergens: [],
      });
      saveToken(data.token);
      setMessages((m) => [...m, { role: "assistant", content: `Signed in. Token saved.` }]);
    } catch (e: any) {
      setMessages((m) => [...m, { role: "error", content: `Auth failed: ${e.message}` }]);
    }
  }

  async function handleEvalToken() {
    try {
      const data = await apiPost("/api/eval/token", {
        diet: "veg",
        allergens: ["peanut"],
        city: "Bengaluru",
        budget: 500,
      });
      saveToken(data.token);
      setMessages((m) => [
        ...m,
        { role: "assistant", content: "Test token created (veg, no peanut, Bengaluru, budget 500) and saved." },
      ]);
    } catch (e: any) {
      setMessages((m) => [...m, { role: "error", content: `Could not create test token: ${e.message}` }]);
    }
  }

  function appendStreamText(delta: string) {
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
        typeof ev.result === "string" ? ev.result.slice(0, 500) : JSON.stringify(ev.result)?.slice(0, 500);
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
      if (ev.name === "preview_order" && !ev.isError && ev.result && typeof ev.result === "object") {
        setPendingPreview(ev.result as PendingPreview);
      }
    } else if (ev.type === "cart") {
      setCart(ev.cart);
    } else if (ev.type === "order") {
      setOrder(ev.order);
      setPendingPreview(null);
      streamingIdx.current = null;
    } else if (ev.type === "error") {
      streamingIdx.current = null;
      setMessages((m) => [...m, { role: "error", content: ev.message }]);
    }
  }

  async function send(text?: string) {
    const content = (text ?? input).trim();
    if (!content || busy) return;
    if (!token) {
      setMessages((m) => [
        ...m,
        { role: "error", content: "Please sign in or create a test token first (top panel)." },
      ]);
      return;
    }
    const history = [...messages.filter((m) => m.role !== "error"), { role: "user" as const, content }];
    setMessages(history);
    setPendingPreview(null);
    setInput("");
    setBusy(true);
    streamingIdx.current = null;
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ messages: history }),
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
      setMessages((m) => [...m, { role: "error", content: `Chat error: ${e.message}` }]);
    } finally {
      setBusy(false);
      streamingIdx.current = null;
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send();
  }

  const cartItems = cart?.items || [];

  return (
    <main>
      <div className="topbar">
        <h1>Twiggy Genie</h1>
        <p>Order food from any AI assistant over MCP — or right here.</p>
      </div>
      <div className="layout">
        <section className="panel">
          <h2>Sign in</h2>
          <div className="auth-row">
            <input placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <input
              type="password"
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <button className="btn" onClick={() => void handleAuth("signup")}>Sign up</button>
            <button className="btn secondary" onClick={() => void handleAuth("login")}>Log in</button>
            <button className="btn secondary" onClick={() => void handleEvalToken()}>
              Get test token
            </button>
          </div>
          <div className="auth-row">
            <input
              placeholder="Bearer token (saved locally)"
              value={token}
              onChange={(e) => saveToken(e.target.value)}
              style={{ flex: 1, minWidth: 260 }}
            />
            <span className="muted">{token ? "token set" : "no token"}</span>
          </div>

          <div className="messages">
            {messages.map((m, i) => (
              <div key={i} className={`msg ${m.role}`}>{m.content}</div>
            ))}
          </div>

          {trace.length > 0 && (
            <>
              <h2>Tool calls</h2>
              <div className="trace">
                {trace.map((t) => (
                  <div key={t.id} className="trace-entry">
                    <div>→ {t.name}({t.argsText})</div>
                    {t.resultText !== undefined && (
                      <div className={t.isError ? "err" : "ok"}>
                        {t.isError ? "error: " : "result: "}{t.resultText}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </>
          )}

          <div className="chips">
            {QUICK_PROMPTS.map((p) => (
              <button key={p} className="chip" onClick={() => void send(p)} disabled={busy}>
                {p}
              </button>
            ))}
          </div>
          {pendingPreview && (
            <div className="confirm-card">
              <h3>Place this order?</h3>
              {(pendingPreview.items || []).map((item) => (
                <div key={item.dish_id} className="cart-item">
                  <span>{item.name || item.dish_id} × {item.qty}</span>
                  <span>₹{item.line_total}</span>
                </div>
              ))}
              <div className="cart-total">
                <span>Total</span>
                <span>₹{pendingPreview.total ?? 0}</span>
              </div>
              {pendingPreview.eta_minutes != null && (
                <p className="muted">Estimated delivery: ~{pendingPreview.eta_minutes} min</p>
              )}
              {pendingPreview.requires_extra_confirmation && (
                <p className="muted">
                  This order is over ₹2000 — tapping Yes will ask you to confirm once more.
                </p>
              )}
              <div className="confirm-actions">
                <button className="btn" disabled={busy} onClick={() => void send("yes")}>
                  Yes, place order
                </button>
                <button
                  className="btn secondary"
                  disabled={busy}
                  onClick={() => void send("No, please do not place this order")}
                >
                  No
                </button>
              </div>
            </div>
          )}
          <form className="composer" onSubmit={onSubmit}>
            <textarea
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
            />
            <button className="btn" type="submit" disabled={busy}>
              {busy ? "Working…" : "Send"}
            </button>
          </form>
        </section>

        <aside className="panel">
          <h2>Live cart</h2>
          {usualText && (
            <div style={{ marginBottom: 12 }}>
              <button className="chip" onClick={() => void send("I'd like my usual, please")}>
                {usualText}
              </button>
            </div>
          )}
          {cartItems.length === 0 ? (
            <p className="muted">Your cart is empty. Ask Genie to add something.</p>
          ) : (
            <>
              {cart?.restaurant_id && <p className="muted">Restaurant: {cart.restaurant_id}</p>}
              {cartItems.map((item) => (
                <div key={item.dish_id} className="cart-item">
                  <span>{item.name || item.dish_id} × {item.qty}</span>
                  <span>₹{item.line_total}</span>
                </div>
              ))}
              <div className="cart-total">
                <span>Total</span>
                <span>₹{cart?.total ?? 0}</span>
              </div>
              <p className="muted">Genie will show a preview and wait for your “yes” before ordering.</p>
            </>
          )}
          {order && (
            <div className="order-card">
              <strong>Order #{order.id}</strong> — {order.status}
              <br />
              Restaurant {order.restaurant_id} · ₹{order.total}
            </div>
          )}
        </aside>
      </div>
    </main>
  );
}
