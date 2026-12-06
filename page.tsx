"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ErrorBanner, StatusBadge } from "@/components/portal/StatusBadge";
import { apiFetch, formatDateTime } from "@/lib/api";

interface GuestTrackResult {
  order_number: string;
  order_status: string;
  fulfillment_status: string;
  shipments: {
    shipment_number: string;
    status: string;
    tracking_number: string | null;
    carrier_name: string | null;
    dispatched_at: string | null;
    delivered_at: string | null;
    tracking_events: {
      id: string;
      status: string;
      location: string | null;
      description: string | null;
      occurred_at: string;
    }[];
  }[];
}

export default function GuestTrackPage() {
  const [orderNumber, setOrderNumber] = useState("");
  const [email, setEmail] = useState("");
  const [result, setResult] = useState<GuestTrackResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const data = await apiFetch<GuestTrackResult>("/store/track", {
        method: "POST",
        body: JSON.stringify({ order_number: orderNumber, email }),
      });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to find order.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-10">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Track Your Order</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Enter your order number and checkout email to view shipment progress.
          </p>
        </div>
        <Link href="/">
          <Button variant="outline" size="sm">
            Back to Store
          </Button>
        </Link>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Order Lookup</CardTitle>
          <CardDescription>
            For privacy, only order status and shipment tracking milestones are displayed.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="order_number">Order Number</Label>
              <Input
                id="order_number"
                required
                placeholder="ORD-20261206-XXXX"
                value={orderNumber}
                onChange={(e) => setOrderNumber(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="email">Email Address</Label>
              <Input
                id="email"
                type="email"
                required
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="sm:col-span-2">
              <Button type="submit" disabled={loading}>
                {loading ? "Checking..." : "Track Shipment"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <ErrorBanner message={error} />

      {result ? (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle>Order {result.order_number}</CardTitle>
              <div className="flex gap-2">
                <StatusBadge status={result.order_status} />
                <StatusBadge status={result.fulfillment_status} />
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {result.shipments.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No shipments have been dispatched for this order yet.
              </p>
            ) : (
              result.shipments.map((s) => (
                <div key={s.shipment_number} className="rounded-lg border p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-medium">{s.shipment_number}</p>
                      <p className="text-xs text-muted-foreground">
                        {s.carrier_name ?? "Manual Carrier"} • Tracking:{" "}
                        {s.tracking_number ?? "Pending"}
                      </p>
                    </div>
                    <StatusBadge status={s.status} />
                  </div>
                  <ol className="space-y-2 border-l pl-4 text-sm">
                    {s.tracking_events.map((ev) => (
                      <li key={ev.id}>
                        <span className="font-medium capitalize">
                          {ev.status.replace(/_/g, " ")}
                        </span>
                        {ev.location ? ` — ${ev.location}` : ""}
                        <div className="text-xs text-muted-foreground">
                          {formatDateTime(ev.occurred_at)}
                          {ev.description ? ` • ${ev.description}` : ""}
                        </div>
                      </li>
                    ))}
                  </ol>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
