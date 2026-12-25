/**
 * Configurable LLM provider selection (Part 1 extension).
 *
 * Provider is chosen by environment variables (process env, or the
 * repo-root .env file -- values are never logged or returned to clients):
 *
 *   LLM_PROVIDER   gemini | groq | openrouter   (preferred provider first)
 *   LLM_MODEL      model override (else per-provider default below)
 *   GEMINI_API_KEY / GROQ_API_KEY / OPENROUTER_API_KEY
 *
 * All three providers are called through their OpenAI-compatible
 * chat-completions endpoint with tool calling. If the preferred provider
 * has no key (or fails before any tool ran), the next provider that has a
 * key configured is tried automatically.
 */

import fs from "fs";
import path from "path";

export type ProviderId = "gemini" | "groq" | "openrouter";

export interface ProviderConfig {
  id: ProviderId;
  baseUrl: string;
  apiKey: string;
  model: string;
  keyEnv: string;
}

const PROVIDER_DEFS: Record<
  ProviderId,
  { baseUrl: string; defaultModel: string; keyEnv: string }
> = {
  gemini: {
    baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai",
    defaultModel: "gemini-2.5-flash",
    keyEnv: "GEMINI_API_KEY",
  },
  groq: {
    baseUrl: "https://api.groq.com/openai/v1",
    defaultModel: "llama-3.3-70b-versatile",
    keyEnv: "GROQ_API_KEY",
  },
  openrouter: {
    baseUrl: "https://openrouter.ai/api/v1",
    defaultModel: "openai/gpt-4o-mini",
    keyEnv: "OPENROUTER_API_KEY",
  },
};

const PROVIDER_ORDER: ProviderId[] = ["gemini", "groq", "openrouter"];

/** Read a variable from process.env, falling back to a local .env file. */
export function readEnvValue(name: string): string | undefined {
  const fromProcess = process.env[name];
  if (fromProcess !== undefined && fromProcess !== "") return fromProcess;
  const candidates = [
    path.join(process.cwd(), ".env"),
    path.join(process.cwd(), "..", ".env"),
    path.join(process.cwd(), "..", "..", ".env"),
  ];
  for (const file of candidates) {
    try {
      const text = fs.readFileSync(/*turbopackIgnore: true*/ file, "utf8");
      for (const line of text.split(/\r?\n/)) {
        const m = line.match(new RegExp(`^\\s*${name}\\s*=\\s*(.+?)\\s*$`));
        if (m) {
          const value = m[1].replace(/^["']|["']$/g, "");
          if (value) return value;
        }
      }
    } catch {
      /* keep looking */
    }
  }
  return undefined;
}

function buildConfig(id: ProviderId): ProviderConfig {
  const def = PROVIDER_DEFS[id];
  return {
    id,
    baseUrl: def.baseUrl,
    apiKey: readEnvValue(def.keyEnv) || "",
    model: readEnvValue("LLM_MODEL") || def.defaultModel,
    keyEnv: def.keyEnv,
  };
}

/**
 * Configured providers in try-order: the LLM_PROVIDER preference first
 * (when valid), then the remaining providers in gemini/groq/openrouter
 * order. Only providers with a key set are included.
 */
export function getConfiguredProviders(): ProviderConfig[] {
  const preferredRaw = (readEnvValue("LLM_PROVIDER") || "").toLowerCase();
  const preferred = PROVIDER_ORDER.includes(preferredRaw as ProviderId)
    ? (preferredRaw as ProviderId)
    : null;
  const order = preferred
    ? [preferred, ...PROVIDER_ORDER.filter((p) => p !== preferred)]
    : PROVIDER_ORDER;
  return order.map(buildConfig).filter((cfg) => cfg.apiKey.length > 0);
}

/** Key-free provider status for the health endpoint. */
export function describeProviders(): {
  active_provider: ProviderId | null;
  model: string | null;
  configured: boolean;
  providers: { id: ProviderId; configured: boolean; model: string }[];
  fallback_order: ProviderId[];
} {
  const configured = getConfiguredProviders();
  const active = configured[0] || null;
  return {
    active_provider: active?.id ?? null,
    model: active?.model ?? null,
    configured: active !== null,
    providers: PROVIDER_ORDER.map((id) => {
      const cfg = buildConfig(id);
      return { id, configured: cfg.apiKey.length > 0, model: cfg.model };
    }),
    fallback_order: configured.map((c) => c.id),
  };
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/**
 * POST JSON with retry+backoff on rate limits (429) and transient 5xx.
 * Returns the final Response (non-retryable statuses are returned as-is).
 * Throws only on network errors after retries are exhausted.
 */
export async function fetchWithRetry(
  url: string,
  init: RequestInit,
  maxAttempts = 4,
): Promise<Response> {
  let lastError: unknown = null;
  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    try {
      const resp = await fetch(url, init);
      if (resp.status === 429 || resp.status === 503) {
        if (attempt < maxAttempts - 1) {
          // Google error bodies carry a RetryInfo retryDelay ("32s");
          // the Retry-After header is usually absent on this API.
          const bodyText = await resp.text().catch(() => "");
          const delayMatch = bodyText.match(/"retryDelay"\s*:\s*"([\d.]+)s"/);
          const retryAfter = Number(resp.headers.get("retry-after") || "");
          let waitMs: number;
          if (delayMatch) {
            waitMs = Math.min((parseFloat(delayMatch[1]) + 1) * 1000, 65000);
          } else if (Number.isFinite(retryAfter) && retryAfter > 0) {
            waitMs = Math.min(retryAfter * 1000, 65000);
          } else {
            waitMs = Math.min(2000 * 2 ** attempt, 65000);
          }
          await sleep(waitMs);
          continue;
        }
      }
      return resp;
    } catch (err) {
      lastError = err;
      if (attempt < maxAttempts - 1) {
        await sleep(Math.min(1000 * 2 ** attempt, 30000));
      }
    }
  }
  throw lastError instanceof Error ? lastError : new Error("provider request failed");
}

/** Error carrying which provider failed, for fallback handling. */
export class ProviderError extends Error {
  providerId: ProviderId;
  status?: number;
  constructor(providerId: ProviderId, message: string, status?: number) {
    super(message);
    this.providerId = providerId;
    this.status = status;
  }
}
