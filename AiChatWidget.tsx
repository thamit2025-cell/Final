"use client";

import React, { useState } from "react";
import { apiFetch } from "@/lib/api";

type PortalKind = "storefront" | "customer" | "admin";

interface PendingAction {
  tool: string;
  status: string;
  preview?: string;
}

interface AiMessage {
  id: string;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  provider_mode?: string | null;
  pending_action_json?: PendingAction | null;
  created_at: string;
}

interface AiChatWidgetProps {
  portal: PortalKind;
  title?: string;
  welcomeMessage?: string;
  suggestedPrompts?: string[];
}

const DEFAULT_SUGGESTIONS: Record<PortalKind, string[]> = {
  storefront: [
    "Find products under $50",
    "What shipping options are available?",
    "What is your return policy?",
  ],
  customer: [
    "Show my recent order status",
    "Check my active returns",
    "List my open support tickets",
  ],
  admin: [
    "Summarize low-stock and out-of-stock inventory",
    "Show current sales and pending order summary",
    "Draft a reply for ticket TKT-1001",
  ],
};

export function AiChatWidget({
  portal,
  title,
  welcomeMessage,
  suggestedPrompts,
}: AiChatWidgetProps) {
  const [open, setOpen] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [guestToken, setGuestToken] = useState<string | null>(null);
  const [messages, setMessages] = useState<AiMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastFailedText, setLastFailedText] = useState<string | null>(null);
  const [providerMode, setProviderMode] = useState<string | null>(null);

  const heading =
    title ||
    (portal === "storefront"
      ? "Shopping Assistant"
      : portal === "customer"
        ? "Customer AI Support"
        : "Admin AI Copilot");

  const intro =
    welcomeMessage ||
    (portal === "storefront"
      ? "Ask about products, prices, shipping methods, or store policies."
      : portal === "customer"
        ? "Ask about your orders, returns, support tickets, or membership."
        : "Ask for inventory summaries, order metrics, or draft ticket replies (permissions enforced).");

  const prompts = suggestedPrompts || DEFAULT_SUGGESTIONS[portal];

  const headersForPortal = (tokenOverride?: string | null): Record<string, string> => {
    const token = tokenOverride ?? guestToken;
    return portal === "storefront" && token ? { "X-AI-Guest-Token": token } : {};
  };

  async function ensureConversation(): Promise<{ id: string; token: string | null }> {
    if (conversationId) {
      return { id: conversationId, token: guestToken };
    }
    const created = await apiFetch<{ id: string; guest_session_token?: string | null }>(
      `/v1/ai/${portal}/conversations`,
      {
        method: "POST",
        body: JSON.stringify({ title: heading }),
      }
    );
    setConversationId(created.id);
    const token = created.guest_session_token ?? null;
    if (token) setGuestToken(token);
    return { id: created.id, token };
  }

  async function sendText(rawText: string) {
    const trimmed = rawText.trim();
    if (!trimmed || loading) return;
    setError(null);
    setLastFailedText(null);
    setLoading(true);
    try {
      const { id, token } = await ensureConversation();
      const res = await apiFetch<{
        user_message: AiMessage;
        assistant_message: AiMessage;
        provider_mode: string;
      }>(`/v1/ai/${portal}/conversations/${id}/messages`, {
        method: "POST",
        headers: headersForPortal(token),
        body: JSON.stringify({ content: trimmed }),
      });
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      setProviderMode(res.provider_mode);
      setInput("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach AI assistant.");
      setLastFailedText(trimmed);
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirmAction(messageId: string, approve: boolean) {
    if (!conversationId) return;
    setError(null);
    try {
      const updated = await apiFetch<AiMessage>(
        `/v1/ai/admin/conversations/${conversationId}/actions/${messageId}/confirm`,
        {
          method: "POST",
          body: JSON.stringify({ approve }),
        }
      );
      setMessages((prev) => prev.map((m) => (m.id === messageId ? updated : m)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action confirmation failed.");
    }
  }

  async function sendFeedback(messageId: string, rating: "positive" | "negative") {
    if (!conversationId) return;
    try {
      await apiFetch(`/v1/ai/${portal}/conversations/${conversationId}/feedback`, {
        method: "POST",
        headers: headersForPortal(),
        body: JSON.stringify({ message_id: messageId, rating }),
      });
    } catch {
      // Non-blocking feedback error
    }
  }

  function handleClearChat() {
    setConversationId(null);
    setGuestToken(null);
    setMessages([]);
    setError(null);
    setLastFailedText(null);
  }

  return (
    <div className="fixed bottom-4 right-4 z-50">
      {!open ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label={`Open ${heading}`}
          className="rounded-full bg-slate-900 px-4 py-3 text-sm font-medium text-white shadow-lg hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-500"
        >
          {heading}
        </button>
      ) : (
        <section
          aria-label={heading}
          className="flex h-[520px] w-[360px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl"
        >
          <header className="flex items-center justify-between border-b bg-slate-900 px-4 py-3 text-white">
            <div>
              <h2 className="text-sm font-semibold">{heading}</h2>
              {providerMode === "local_grounded_dev" && (
                <p className="text-[11px] text-amber-300">Dev Grounded Mode (ChatterMate live API unconfigured)</p>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleClearChat}
                className="rounded px-2 py-1 text-xs text-slate-200 hover:bg-slate-800"
              >
                Clear
              </button>
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Close chat"
                className="rounded px-2 py-1 text-xs text-slate-200 hover:bg-slate-800"
              >
                Close
              </button>
            </div>
          </header>

          <div className="flex-1 space-y-3 overflow-y-auto p-3 text-sm">
            {messages.length === 0 && (
              <div className="space-y-3">
                <p className="rounded-lg bg-slate-100 p-3 text-slate-700">{intro}</p>
                <div className="space-y-1.5">
                  <p className="text-xs font-medium text-slate-500">Suggested questions</p>
                  {prompts.map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => sendText(p)}
                      className="block w-full rounded-md border border-slate-200 px-3 py-1.5 text-left text-xs text-slate-700 hover:bg-slate-50"
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div
                key={m.id}
                className={`rounded-lg p-3 whitespace-pre-wrap ${
                  m.role === "user"
                    ? "ml-8 bg-slate-900 text-white"
                    : "mr-6 border border-slate-200 bg-slate-50 text-slate-800"
                }`}
              >
                <div>{m.content}</div>
                {m.pending_action_json && m.pending_action_json.status === "proposed" && portal === "admin" && (
                  <div className="mt-2 rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">
                    <p className="font-semibold">Action Preview ({m.pending_action_json.tool})</p>
                    <p className="mt-1">Explicit staff confirmation required before recording approval.</p>
                    <div className="mt-2 flex gap-2">
                      <button
                        type="button"
                        onClick={() => handleConfirmAction(m.id, true)}
                        className="rounded bg-emerald-700 px-2.5 py-1 font-medium text-white hover:bg-emerald-800"
                      >
                        Confirm
                      </button>
                      <button
                        type="button"
                        onClick={() => handleConfirmAction(m.id, false)}
                        className="rounded bg-rose-700 px-2.5 py-1 font-medium text-white hover:bg-rose-800"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                )}
                {m.pending_action_json && m.pending_action_json.status !== "proposed" && (
                  <p className="mt-1 text-[11px] font-medium text-slate-500">
                    Action status: {m.pending_action_json.status}
                  </p>
                )}
                {m.role === "assistant" && (
                  <div className="mt-2 flex gap-2 text-[11px] text-slate-500">
                    <button
                      type="button"
                      onClick={() => sendFeedback(m.id, "positive")}
                      className="hover:text-slate-900"
                    >
                      Helpful
                    </button>
                    <button
                      type="button"
                      onClick={() => sendFeedback(m.id, "negative")}
                      className="hover:text-slate-900"
                    >
                      Not helpful
                    </button>
                  </div>
                )}
              </div>
            ))}

            {loading && <p className="text-xs italic text-slate-500">Assistant is thinking...</p>}

            {error && (
              <div className="rounded-md border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-800">
                <p>{error}</p>
                {lastFailedText && (
                  <button
                    type="button"
                    onClick={() => sendText(lastFailedText)}
                    className="mt-1.5 rounded bg-rose-700 px-2 py-1 text-white"
                  >
                    Retry
                  </button>
                )}
              </div>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendText(input);
            }}
            className="flex gap-2 border-t p-2.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Type your message..."
              aria-label="Chat message"
              className="flex-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:border-slate-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              Send
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
