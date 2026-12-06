"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Award,
  BarChart3,
  Bell,
  Bot,
  Boxes,
  FileText,
  Landmark,
  LayoutDashboard,
  LifeBuoy,
  LogOut,
  Menu,
  Package,
  RotateCcw,
  ScrollText,
  Settings,
  Shield,
  ShoppingBag,
  Truck,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { AiChatWidget } from "@/components/ai/AiChatWidget";
import { apiFetch } from "@/lib/api";

export interface AdminNavItem {
  href: string;
  label: string;
  permission?: string;
  icon: React.ComponentType<{ className?: string }>;
}

const ADMIN_NAV: AdminNavItem[] = [
  { href: "/admin", label: "Overview", permission: "reports:read", icon: LayoutDashboard },
  { href: "/admin/products", label: "Products", permission: "reports:read", icon: ShoppingBag },
  { href: "/admin/inventory", label: "Inventory", permission: "inventory:read", icon: Boxes },
  { href: "/admin/orders", label: "Orders", permission: "orders:read", icon: Package },
  { href: "/admin/shipping", label: "Shipping", permission: "shipping:read", icon: Truck },
  { href: "/admin/returns", label: "Returns", permission: "returns:read", icon: RotateCcw },
  { href: "/admin/support", label: "Support", permission: "support:read", icon: LifeBuoy },
  { href: "/admin/finance", label: "Finance & BNPL", permission: "bnpl:read", icon: Landmark },
  { href: "/admin/membership", label: "Membership", permission: "membership:read", icon: Award },
  { href: "/admin/reports", label: "Reports", permission: "reports:read", icon: BarChart3 },
  { href: "/admin/cms", label: "CMS", permission: "cms:read", icon: FileText },
  { href: "/admin/staff", label: "Staff & Roles", permission: "staff:read", icon: Shield },
  { href: "/admin/ai-monitor", label: "AI Monitor", permission: "ai:read", icon: Bot },
  { href: "/admin/settings", label: "Settings", permission: "settings:read", icon: Settings },
  { href: "/admin/audit-logs", label: "Audit Logs", permission: "audit:read", icon: ScrollText },
  { href: "/admin/health", label: "System Health", permission: "health:read", icon: Activity },
];

export function AdminShell({
  title,
  breadcrumb,
  permissions,
  children,
}: {
  title: string;
  breadcrumb?: string;
  permissions?: string[];
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const visibleNav = permissions
    ? ADMIN_NAV.filter(
        (item) =>
          !item.permission ||
          permissions.includes("*:*") ||
          permissions.includes(item.permission)
      )
    : ADMIN_NAV;

  async function handleLogout() {
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } catch {
      // Ignore network/expired errors on logout
    } finally {
      router.push("/");
    }
  }

  return (
    <div className="min-h-screen bg-muted/20">
      <header className="sticky top-0 z-30 border-b bg-background">
        <div className="flex h-16 items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="lg:hidden"
              aria-label="Toggle admin sidebar"
              onClick={() => setSidebarOpen((v) => !v)}
            >
              {sidebarOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </Button>
            <Link href="/admin" className="font-semibold tracking-tight">
              MicroFlex Admin
            </Link>
            <nav aria-label="Breadcrumb" className="hidden text-xs text-muted-foreground sm:block">
              Admin / {breadcrumb ?? title}
            </nav>
          </div>
          <div className="flex items-center gap-2">
            <Link href="/">
              <Button variant="ghost" size="sm">
                Storefront
              </Button>
            </Link>
            <Link href="/admin/health" aria-label="Admin notifications and health">
              <Button variant="ghost" size="icon">
                <Bell className="h-4 w-4" />
              </Button>
            </Link>
            <Button type="button" variant="outline" size="sm" onClick={handleLogout}>
              <LogOut className="mr-2 h-4 w-4" />
              Logout
            </Button>
          </div>
        </div>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-[240px_1fr]">
        <aside
          aria-label="Admin navigation"
          className={`${sidebarOpen ? "block" : "hidden"} border-r bg-background p-3 lg:block lg:min-h-[calc(100vh-4rem)]`}
        >
          <nav className="space-y-1">
            {visibleNav.map((item) => {
              const Icon = item.icon;
              const active =
                item.href === "/admin"
                  ? pathname === "/admin"
                  : pathname.startsWith(item.href.split("?")[0]);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setSidebarOpen(false)}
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

        <main className="p-4 sm:p-6">
          <h1 className="mb-6 text-2xl font-bold tracking-tight">{title}</h1>
          {children}
        </main>
      </div>
      <AiChatWidget portal="admin" />
    </div>
  );
}
