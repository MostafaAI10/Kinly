import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { Send } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { EmptyState, PageHeader, QueryState } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { Caregiver, ChatMessage, Conversation, Paginated } from "@/lib/types";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/app/messages")({
  validateSearch: (search: Record<string, unknown>): { c?: string } => {
    const c = search["c"];
    return typeof c === "string" && c !== "" ? { c } : {};
  },
  component: Messages,
});

function PartnerName({ conversation }: { conversation: Conversation }) {
  const { t } = useI18n();
  const { user } = useAuth();
  const isFamily = user?.role === "family";
  const caregiver = useQuery({
    queryKey: ["caregivers", conversation.caregiver_id],
    queryFn: () => api<Caregiver>(`/caregivers/${conversation.caregiver_id}`),
    enabled: isFamily,
  });
  return <>{isFamily ? (caregiver.data?.full_name ?? t("Caregiver")) : t("Family")}</>;
}

function Thread({ conversation }: { conversation: Conversation }) {
  const { t, dateTime } = useI18n();
  const { user } = useAuth();
  const [draft, setDraft] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const messages = useQuery({
    queryKey: ["conversations", conversation.id, "messages"],
    queryFn: () =>
      api<Paginated<ChatMessage>>(`/conversations/${conversation.id}/messages`, {
        query: { limit: 100 },
      }),
    refetchInterval: 10_000,
  });
  const send = useAction(
    () =>
      post<ChatMessage>(`/conversations/${conversation.id}/messages`, { content: draft.trim() }),
    {
      onSuccess: () => setDraft(""),
    },
  );
  const count = messages.data?.items.length ?? 0;
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
    if (count > 0) void post(`/conversations/${conversation.id}/read`).catch(() => undefined);
  }, [count, conversation.id]);
  const ordered = (messages.data?.items ?? []).toSorted((a, b) =>
    a.created_at.localeCompare(b.created_at),
  );
  return (
    <div className="flex h-[32rem] min-w-0 flex-col border bg-card">
      <p className="border-b px-5 py-3 font-medium">
        <PartnerName conversation={conversation} />
      </p>
      <div className="flex-1 space-y-3 overflow-y-auto p-5" aria-live="polite">
        <QueryState query={messages}>
          {() =>
            ordered.length === 0 ? (
              <p className="text-center text-sm text-muted-foreground">
                {t("No messages yet. Say hello.")}
              </p>
            ) : (
              ordered.map((message) => {
                const mine = message.sender_id === user?.id;
                return (
                  <div
                    key={message.id}
                    className={cn("flex", mine ? "justify-end" : "justify-start")}
                  >
                    <div
                      className={cn(
                        "max-w-[80%] px-3.5 py-2 text-sm",
                        mine ? "bg-primary text-primary-foreground" : "bg-muted",
                      )}
                    >
                      <p dir="auto" className="break-words whitespace-pre-wrap">
                        {message.content}
                      </p>
                      <p
                        className={cn(
                          "mt-1 font-mono text-[0.65rem]",
                          mine ? "text-primary-foreground/70" : "text-muted-foreground",
                        )}
                      >
                        {dateTime(message.created_at)}
                      </p>
                    </div>
                  </div>
                );
              })
            )
          }
        </QueryState>
        <div ref={end} />
      </div>
      <form
        className="flex gap-2 border-t p-3"
        onSubmit={(event) => {
          event.preventDefault();
          if (draft.trim() !== "") send.mutate(undefined);
        }}
      >
        <Input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={t("Write a message")}
          aria-label={t("Write a message")}
          dir="auto"
        />
        <Button type="submit" variant="cta" disabled={send.isPending || draft.trim() === ""}>
          <Send className="rtl:-scale-x-100" /> {t("Send")}
        </Button>
      </form>
    </div>
  );
}

function Messages() {
  const { t, dateTime } = useI18n();
  const search = Route.useSearch();
  const conversations = useQuery({
    queryKey: ["conversations"],
    queryFn: () => api<Conversation[]>("/conversations"),
  });
  return (
    <>
      <PageHeader
        eyebrow={t("Messages")}
        title={t("Conversations")}
        description={t(
          "Chat between a family and a caregiver. A conversation opens when an offer is accepted.",
        )}
      />
      <QueryState query={conversations}>
        {(data) => {
          const active = data.find((c) => c.id === search.c) ?? data[0];
          if (!active) {
            return (
              <EmptyState
                title={t("No conversations yet")}
                description={t("Message a caregiver from their profile, or accept an offer.")}
              />
            );
          }
          return (
            <div className="grid gap-4 lg:grid-cols-[17rem_minmax(0,1fr)]">
              <ul className="content-start border bg-card">
                {data.map((conversation) => (
                  <li key={conversation.id} className="border-b last:border-b-0">
                    <Link
                      to="/app/messages"
                      search={{ c: conversation.id }}
                      className={cn(
                        "block border-s-2 px-4 py-3 hover:bg-muted",
                        conversation.id === active.id
                          ? "border-coral bg-muted"
                          : "border-transparent",
                      )}
                    >
                      <span className="block font-medium">
                        <PartnerName conversation={conversation} />
                      </span>
                      <span className="block font-mono text-xs text-muted-foreground">
                        {dateTime(conversation.last_message_at ?? conversation.created_at)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
              <Thread key={active.id} conversation={active} />
            </div>
          );
        }}
      </QueryState>
    </>
  );
}
