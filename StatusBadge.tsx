"use client";

import React from "react";
import { Badge } from "@/components/ui/badge";

const POSITIVE = new Set([
  "active",
  "paid",
  "fulfilled",
  "delivered",
  "approved",
  "resolved",
  "published",
  "healthy",
  "simulated_completed",
  "in_stock",
]);

const WARNING = new Set([
  "pending",
  "processing",
  "partially_fulfilled",
  "partially_refunded",
  "in_transit",
  "out_for_delivery",
  "requested",
  "inspecting",
  "waiting_for_customer",
  "waiting_for_staff",
  "low_stock",
  "degraded",
  "draft",
]);

const NEGATIVE = new Set([
  "cancelled",
  "rejected",
  "failed",
  "delivery_failed",
  "returned_to_sender",
  "suspended",
  "locked",
  "out_of_stock",
  "unhealthy",
  "unavailable",
  "urgent",
]);

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const val = (status ?? "unknown").toLowerCase();
  let cls = "bg-secondary text-secondary-foreground";
  if (POSITIVE.has(val)) {
    cls = "bg-emerald-100 text-emerald-800 border-emerald-200";
  } else if (WARNING.has(val)) {
    cls = "bg-amber-100 text-amber-800 border-amber-200";
  } else if (NEGATIVE.has(val)) {
    cls = "bg-rose-100 text-rose-800 border-rose-200";
  }
  return (
    <Badge variant="outline" className={`capitalize font-medium ${cls}`}>
      {val.replace(/_/g, " ")}
    </Badge>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div
      role="status"
      className="flex flex-col items-center justify-center rounded-lg border border-dashed p-10 text-center"
    >
      <p className="text-base font-semibold">{title}</p>
      <p className="mt-1 max-w-md text-sm text-muted-foreground">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div
      role="alert"
      className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
    >
      {message}
    </div>
  );
}

export function SuccessBanner({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div
      role="status"
      className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
    >
      {message}
    </div>
  );
}

export function LoadingRows({ count = 4 }: { count?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading content">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="h-12 w-full animate-pulse rounded-md bg-muted" />
      ))}
    </div>
  );
}
