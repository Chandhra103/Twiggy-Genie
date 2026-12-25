/**
 * GET /api/llm/health -- which LLM provider is active (never any key).
 *
 * Response: {status, configured, active_provider, model, providers:
 * [{id, configured, model}], fallback_order: [...]}
 */

import { describeProviders } from "../../../../lib/llmProviders";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const info = describeProviders();
  return Response.json({
    status: info.configured ? "ok" : "not_configured",
    configured: info.configured,
    active_provider: info.active_provider,
    model: info.model,
    providers: info.providers,
    fallback_order: info.fallback_order,
  });
}
