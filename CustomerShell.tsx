"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Award,
  Bell,
  Heart,
  Landmark,
  LayoutDashboard,
  LifeBuoy,
  LogOut,
  MapPin,
  Menu,
  Package,
  RotateCcw,
  ShieldCheck,
  ShoppingBag,
  User as UserIcon,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { AiChatWidget } from "@/components/ai/AiChatWidget";
import { apiFetch } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/account", label: "Dashboard", icon: LayoutDashboard },
  { href: "/account/orders", label: "Orders", icon: Package },
  { href: "/account/returns", label: "Returns & Refunds", icon: RotateCcw },
  { href: "/account/membership", label: "Membership & Loyalty", icon: Award },
  { href: "/account/bnpl", label: "BNPL & Credit", icon: Landmark },
  { href: "/account/wishlist", label: "Wishlist", icon: Heart },
  { href: "/account/addresses", label: "Address Book", icon: MapPin },
  { href: "/account/profile", label: "Profile", icon: UserIcon },
  { href: "/account/security", label: "Security", icon: ShieldCheck },
  { href: "/account/support", label: "Support Tickets", icon: LifeBuoy },
  { href: "/account/notifications", label: "Notifications", icon: Bell },
];

export function CustomerShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } catch {
      // Clear client state even if session was already expired
    } finally {
      setLoggingOut(false);
      router.push("/");
    }
  }

  return (
    <div className="min-h-screen bg-muted/30">
      <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="lg:hidden"
              aria-label="Toggle customer navigation"
              onClick={() => setMobileOpen((v) => !v)}
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </Button>
            <Link href="/" className="font-semibold tracking-tight">
              MicroFlex Commerce
            </Link>
            <span className="hidden text-xs text-muted-foreground sm:inline">
              / Customer Portal
            </span>
          </div>
          <div className="flex items-center gap-2">
            <Link href="/products">
              <Button variant="ghost" size="sm">
                <ShoppingBag className="mr-1.5 h-4 w-4" />
                Shop
              </Button>
            </Link>
            <Link href="/track">
              <Button variant="ghost" size="sm">
                Track Order
              </Button>
            </Link>
            <Link href="/faq">
              <Button variant="ghost" size="sm">
                FAQ
              </Button>
            </Link>
            <Link href="/account/notifications" aria-label="Notifications">
              <Button variant="ghost" size="icon">
                <Bell className="h-4 w-4" />
              </Button>
            </Link>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleLogout}
              disabled={loggingOut}
            >
              <LogOut className="mr-2 h-4 w-4" />
              {loggingOut ? "Signing out..." : "Logout"}
            </Button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[240px_1fr]">
        <aside
          aria-label="Customer account navigation"
          className={`${mobileOpen ? "block" : "hidden"} lg:block`}
        >
          <nav className="space-y-1 rounded-lg border bg-background p-3">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active =
                item.href === "/account"
                  ? pathname === "/account"
                  : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                    active
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </aside>

        <main className="min-w-0 space-y-6">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            {subtitle ? <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p> : null}
          </div>
          {children}
        </main>
      </div>
      <AiChatWidget portal="customer" />
    </div>
  );
}
