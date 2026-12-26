import { useEffect, useState } from "react";
import { Send } from "lucide-react";
import { apiRequest, ApiError } from "../lib/api";
import { t } from "../lib/i18n";
import type { ChatMessage, Conversation, Lang, User } from "../types/api";

interface Props {
  lang: Lang;
  user: User;
}

export function MessagingPanel({ lang, user }: Props) {
  const copy = t(lang);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function loadConversations() {
    try {
      const list = await apiRequest<Conversation[]>("/conversations", { lang });
      setConversations(list);
      if (!activeId && list.length > 0) setActiveId(list[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function loadMessages(convId: string) {
    try {
      const res = await apiRequest<{ items: ChatMessage[] }>(`/conversations/${convId}/messages`, { lang });
      setMessages(res.items);
      await apiRequest(`/conversations/${convId}/read`, { method: "POST", lang });
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  useEffect(() => {
    loadConversations();
  }, []);

  useEffect(() => {
    if (activeId) loadMessages(activeId);
  }, [activeId]);

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    if (!activeId || !draft.trim()) return;
    setError(null);
    try {
      const sent = await apiRequest<ChatMessage>(`/conversations/${activeId}/messages`, {
        method: "POST",
        lang,
        body: { content: draft.trim() },
      });
      setMessages((prev) => [...prev, sent]);
      setDraft("");
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      <div className="rounded-xl border border-kinly-border bg-white p-4 lg:col-span-4">
        <h2 className="mb-3 text-base font-semibold text-kinly-ink">{copy.messages}</h2>
        {conversations.length === 0 ? (
          <p className="text-sm text-kinly-slate">{copy.noData}</p>
        ) : (
          <ul className="divide-y divide-kinly-border">
            {conversations.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  onClick={() => setActiveId(c.id)}
                  className={`w-full py-2.5 px-2 text-start text-sm rounded-lg ${
                    activeId === c.id ? "bg-kinly-pineSoft font-semibold text-kinly-pineDeep" : "hover:bg-kinly-porcelain"
                  }`}
                >
                  <div>{lang === "ar" ? "محادثة" : "Conversation"} #{c.id.slice(0, 8)}</div>
                  {c.booking_id && (
                    <div className="text-xs text-kinly-slate">
                      {lang === "ar" ? "حجز" : "Booking"} #{c.booking_id.slice(0, 8)}
                    </div>
                  )}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="flex flex-col rounded-xl border border-kinly-border bg-white p-4 lg:col-span-8 min-h-[380px]">
        {error && <p className="mb-2 text-sm text-kinly-coral">{error}</p>}
        <div className="flex-1 space-y-2.5 overflow-y-auto pe-1">
          {messages.length === 0 ? (
            <p className="text-sm text-kinly-slate">{copy.noData}</p>
          ) : (
            messages.map((m) => {
              const mine = m.sender_id === user.id;
              return (
                <div key={m.id} className={`flex ${mine ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-[78%] rounded-xl px-3.5 py-2 text-sm ${
                      mine ? "bg-kinly-pine text-white" : "bg-kinly-porcelain text-kinly-ink border border-kinly-border"
                    }`}
                  >
                    <p>{m.content}</p>
                    <span className={`mt-1 block text-[11px] ${mine ? "text-white/75" : "text-kinly-slate"}`}>
                      {new Date(m.created_at).toLocaleString(lang === "ar" ? "ar-EG" : "en-GB")}
                    </span>
                  </div>
                </div>
              );
            })
          )}
        </div>

        <form onSubmit={handleSend} className="mt-4 flex gap-2 border-t border-kinly-border pt-3">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            disabled={!activeId}
            placeholder={lang === "ar" ? "اكتب رسالة..." : "Write a message..."}
            className="flex-1 rounded-lg border border-kinly-border px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={!activeId || !draft.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-kinly-pine px-4 py-2 text-sm font-semibold text-white hover:bg-kinly-pineDeep disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            {copy.sendMessage}
          </button>
        </form>
      </div>
    </div>
  );
}
