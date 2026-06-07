'use client';

import { useState, useEffect, useMemo } from "react";
import { api } from "@/lib/api";
import Link from "next/link";

type Transaction = {
  id: string;
  amount: string;
  phone_number: string;
  status: string;
  receipt_number: string;
  created_at: string;
};

// ─── Loading Skeleton ────────────────────────────────────────────────────────

function DashboardSkeleton() {
  return (
    <div className="max-w-5xl mx-auto space-y-8 animate-pulse">
      {/* Header skeleton */}
      <div className="space-y-2">
        <div className="h-8 w-64 bg-zinc-200 rounded-lg" />
        <div className="h-4 w-48 bg-zinc-100 rounded-md" />
      </div>

      {/* Stats skeleton */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="bg-white border border-zinc-200 rounded-2xl p-5 space-y-3">
            <div className="h-8 w-8 bg-zinc-100 rounded-lg" />
            <div className="h-7 w-16 bg-zinc-200 rounded-md" />
            <div className="h-4 w-20 bg-zinc-100 rounded-md" />
          </div>
        ))}
      </div>

      {/* Quick actions skeleton */}
      <div>
        <div className="h-5 w-28 bg-zinc-200 rounded-md mb-4" />
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-16 bg-white border border-zinc-200 rounded-xl" />
          ))}
        </div>
      </div>

      {/* Transactions skeleton */}
      <div className="bg-white border border-zinc-200 rounded-2xl overflow-hidden">
        <div className="px-6 py-4 border-b border-zinc-100">
          <div className="h-5 w-40 bg-zinc-200 rounded-md" />
        </div>
        <div className="p-6 space-y-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="flex items-center gap-4">
              <div className="h-4 w-20 bg-zinc-100 rounded-md" />
              <div className="h-4 w-16 bg-zinc-100 rounded-md" />
              <div className="h-4 w-28 bg-zinc-100 rounded-md" />
              <div className="h-5 w-16 bg-zinc-100 rounded-full" />
              <div className="h-4 w-24 bg-zinc-100 rounded-md ml-auto" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ─── Status Badge ────────────────────────────────────────────────────────────

function StatusBadge({ status }: { status: string }) {
  const config: Record<string, { bg: string; text: string; label: string; dot: string }> = {
    success: { bg: "bg-lipia-50", text: "text-lipia-700", label: "Success", dot: "bg-lipia-500" },
    failed: { bg: "bg-red-50", text: "text-red-700", label: "Failed", dot: "bg-red-500" },
    pending: { bg: "bg-amber-50", text: "text-amber-700", label: "Pending", dot: "bg-amber-400" },
    requested: { bg: "bg-blue-50", text: "text-blue-700", label: "Requested", dot: "bg-blue-500" },
    cancelled: { bg: "bg-zinc-100", text: "text-zinc-600", label: "Cancelled", dot: "bg-zinc-400" },
  };

  const c = config[status] || config.pending;

  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium ${c.bg} ${c.text}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${c.dot}`} />
      {c.label}
    </span>
  );
}

// ─── Stat Card ───────────────────────────────────────────────────────────────

function StatCard({
  label,
  value,
  icon,
  trend,
  color,
}: {
  label: string;
  value: string;
  icon: string;
  trend?: { direction: "up" | "down"; label: string };
  color: "emerald" | "amber" | "blue" | "rose";
}) {
  const gradients: Record<string, string> = {
    emerald: "from-lipia-500 to-lipia-400",
    amber: "from-amber-500 to-amber-400",
    blue: "from-blue-500 to-blue-400",
    rose: "from-rose-500 to-rose-400",
  };

  return (
    <div className="group relative bg-white border border-zinc-200 rounded-2xl p-5 shadow-sm hover:shadow-md hover:border-zinc-300 transition-all duration-200">
      {/* Top accent bar */}
      <div className={`absolute top-0 left-4 right-4 h-0.5 bg-gradient-to-r ${gradients[color]} rounded-full opacity-60 group-hover:opacity-100 transition-opacity`} />

      <div className="flex items-start justify-between mb-3">
        <div className={`w-10 h-10 rounded-xl bg-gradient-to-br ${gradients[color]} flex items-center justify-center text-lg shadow-sm`}>
          {icon}
        </div>
        {trend && (
          <span
            className={`inline-flex items-center gap-0.5 text-xs font-medium px-1.5 py-0.5 rounded-md ${
              trend.direction === "up"
                ? "bg-lipia-50 text-lipia-600"
                : "bg-rose-50 text-rose-600"
            }`}
          >
            <svg
              className={`w-3 h-3 ${trend.direction === "up" ? "" : "rotate-180"}`}
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 10l7-7m0 0l7 7m-7-7v18" />
            </svg>
            {trend.label}
          </span>
        )}
      </div>
      <div className="text-2xl font-bold text-zinc-900 tabular-nums">{value}</div>
      <div className="text-sm text-zinc-500 mt-0.5">{label}</div>
    </div>
  );
}

// ─── Main Page ───────────────────────────────────────────────────────────────

export default function DashboardPage() {
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [showStkPush, setShowStkPush] = useState(false);
  const [stkForm, setStkForm] = useState({
    amount: "",
    phone_number: "",
    account_reference: "",
    transaction_desc: "Payment",
  });
  const [stkResult, setStkResult] = useState<string | null>(null);
  const [stkError, setStkError] = useState<string | null>(null);
  const [stkSubmitting, setStkSubmitting] = useState(false);

  useEffect(() => {
    api.getTransactions("?page=1&page_size=5")
      .then((data) => setTransactions(data.results as Transaction[]))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  async function handleStkPush(e: React.FormEvent) {
    e.preventDefault();
    setStkResult(null);
    setStkError(null);
    setStkSubmitting(true);

    try {
      const data = await api.stkPush({
        amount: parseFloat(stkForm.amount),
        phone_number: stkForm.phone_number,
        account_reference: stkForm.account_reference,
        transaction_desc: stkForm.transaction_desc,
      });
      setStkResult(`✅ Payment initiated! Checkout ID: ${(data as any).checkout_request_id}`);
      setStkForm({ amount: "", phone_number: "", account_reference: "", transaction_desc: "Payment" });
      api.getTransactions("?page=1&page_size=5")
        .then((d) => setTransactions(d.results as Transaction[]))
        .catch(() => {});
    } catch (err) {
      setStkError(err instanceof Error ? err.message : "Payment failed");
    } finally {
      setStkSubmitting(false);
    }
  }

  // ── Derived data ──────────────────────────────────────────────────────────

  const stats = useMemo(() => {
    const total = transactions.length;
    const successful = transactions.filter((t) => t.status === "success").length;
    const pending = transactions.filter((t) => t.status === "pending" || t.status === "requested").length;
    const failed = transactions.filter((t) => t.status === "failed").length;
    const successRate = total > 0 ? Math.round((successful / total) * 100) : 0;

    return { total, successful, pending, failed, successRate };
  }, [transactions]);

  const greeting = (() => {
    const hour = new Date().getHours();
    if (hour < 12) return "Good morning";
    if (hour < 17) return "Good afternoon";
    return "Good evening";
  })();

  const today = new Date().toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });

  // ── Render ─────────────────────────────────────────────────────────────────

  if (loading) {
    return (
      <div className="p-4 sm:p-6 lg:p-8">
        <DashboardSkeleton />
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <div className="max-w-5xl mx-auto space-y-8">

        {/* ════ Header with Greeting ════ */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-zinc-900">
              {greeting}! 👋
            </h1>
            <p className="mt-1 text-sm text-zinc-500">{today}</p>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setShowStkPush(!showStkPush)}
              className="group relative inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-br from-lipia-500 to-lipia-600 text-white text-sm font-semibold hover:from-lipia-600 hover:to-lipia-700 active:scale-[0.97] transition-all duration-150 shadow-lg shadow-lipia-200"
            >
              {showStkPush ? (
                <>
                  <span className="text-lg leading-none">✕</span>
                  Close
                </>
              ) : (
                <>
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                  </svg>
                  New Payment
                </>
              )}
            </button>
          </div>
        </div>

        {/* ════ Success Rate Bar ════ */}
        {stats.total > 0 && (
          <div className="bg-white border border-zinc-200 rounded-2xl p-5 shadow-sm">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-medium text-zinc-700">Success Rate</span>
              <span className="text-sm font-bold text-zinc-900 tabular-nums">{stats.successRate}%</span>
            </div>
            <div className="h-2.5 bg-zinc-100 rounded-full overflow-hidden">
              <div
                className="h-full rounded-full bg-gradient-to-r from-lipia-400 to-lipia-500 transition-all duration-1000 ease-out"
                style={{ width: `${stats.successRate}%` }}
              />
            </div>
            <div className="flex items-center justify-between mt-1.5">
              <span className="text-xs text-zinc-400">{stats.successful} successful</span>
              <span className="text-xs text-zinc-400">{stats.failed} failed</span>
            </div>
          </div>
        )}

        {/* ════ Stats Grid ════ */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <StatCard
            label="Total Transactions"
            value={stats.total.toString()}
            icon="💳"
            color="blue"
          />
          <StatCard
            label="Successful"
            value={stats.successful.toString()}
            icon="✅"
            trend={stats.total > 0 ? { direction: "up", label: `${stats.successRate}%` } : undefined}
            color="emerald"
          />
          <StatCard
            label="Pending"
            value={stats.pending.toString()}
            icon="⏳"
            color="amber"
          />
          <StatCard
            label="Failed"
            value={stats.failed.toString()}
            icon="❌"
            color="rose"
          />
        </div>

        {/* ════ Quick Actions ════ */}
        <div>
          <h2 className="text-sm font-semibold text-zinc-500 uppercase tracking-wider mb-3">
            Quick Actions
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <button
              onClick={() => setShowStkPush(true)}
              className="flex items-center gap-3 p-4 bg-white border border-zinc-200 rounded-xl hover:border-lipia-200 hover:bg-lipia-50/30 hover:shadow-sm transition-all duration-150 group"
            >
              <div className="w-9 h-9 rounded-lg bg-lipia-100 flex items-center justify-center text-lg group-hover:scale-110 transition-transform">
                💳
              </div>
              <div className="text-left">
                <div className="text-sm font-medium text-zinc-900">Send Payment</div>
                <div className="text-xs text-zinc-500">STK Push</div>
              </div>
            </button>
            <Link
              href="/dashboard/payment-links"
              className="flex items-center gap-3 p-4 bg-white border border-zinc-200 rounded-xl hover:border-blue-200 hover:bg-blue-50/30 hover:shadow-sm transition-all duration-150 group"
            >
              <div className="w-9 h-9 rounded-lg bg-blue-100 flex items-center justify-center text-lg group-hover:scale-110 transition-transform">
                🔗
              </div>
              <div className="text-left">
                <div className="text-sm font-medium text-zinc-900">Create Link</div>
                <div className="text-xs text-zinc-500">Payment Link</div>
              </div>
            </Link>
            <Link
              href="/dashboard/api-keys"
              className="flex items-center gap-3 p-4 bg-white border border-zinc-200 rounded-xl hover:border-amber-200 hover:bg-amber-50/30 hover:shadow-sm transition-all duration-150 group"
            >
              <div className="w-9 h-9 rounded-lg bg-amber-100 flex items-center justify-center text-lg group-hover:scale-110 transition-transform">
                🔑
              </div>
              <div className="text-left">
                <div className="text-sm font-medium text-zinc-900">API Keys</div>
                <div className="text-xs text-zinc-500">Manage Access</div>
              </div>
            </Link>
            <Link
              href="/dashboard/transactions"
              className="flex items-center gap-3 p-4 bg-white border border-zinc-200 rounded-xl hover:border-rose-200 hover:bg-rose-50/30 hover:shadow-sm transition-all duration-150 group"
            >
              <div className="w-9 h-9 rounded-lg bg-rose-100 flex items-center justify-center text-lg group-hover:scale-110 transition-transform">
                📊
              </div>
              <div className="text-left">
                <div className="text-sm font-medium text-zinc-900">All Transactions</div>
                <div className="text-xs text-zinc-500">Full History</div>
              </div>
            </Link>
          </div>
        </div>

        {/* ════ STK Push Form Panel ════ */}
        <div
          className={`transition-all duration-300 ease-in-out overflow-hidden ${
            showStkPush ? "max-h-[700px] opacity-100" : "max-h-0 opacity-0"
          }`}
        >
          <div className="bg-gradient-to-br from-white to-zinc-50 border border-zinc-200 rounded-2xl p-6 shadow-sm">
            <div className="flex items-center gap-3 mb-5">               <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-lipia-400 to-lipia-500 flex items-center justify-center text-lg shadow-sm">
                💳
              </div>
              <div>
                <h2 className="text-lg font-semibold text-zinc-900">Initiate STK Push</h2>
                <p className="text-xs text-zinc-500">Send an M-Pesa payment prompt to a phone number</p>
              </div>
            </div>
            <form onSubmit={handleStkPush} className="space-y-4">
              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1.5">
                    Amount <span className="text-zinc-400">(KES)</span>
                  </label>
                  <div className="relative">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-sm text-zinc-400 font-medium">
                      KES
                    </span>
                    <input
                      type="number"
                      required
                      min="1"
                      value={stkForm.amount}
                      onChange={(e) => setStkForm((f) => ({ ...f, amount: e.target.value }))}
                      className="block w-full rounded-xl border border-zinc-300 pl-12 pr-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500 focus:border-lipia-500 transition-shadow"
                      placeholder="1,000"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1.5">Phone Number</label>
                  <input
                    type="tel"
                    required
                    value={stkForm.phone_number}
                    onChange={(e) => setStkForm((f) => ({ ...f, phone_number: e.target.value }))}
                    className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500 focus:border-lipia-500 transition-shadow"
                    placeholder="254712345678"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1.5">Account Reference</label>
                  <input
                    type="text"
                    required
                    value={stkForm.account_reference}
                    onChange={(e) => setStkForm((f) => ({ ...f, account_reference: e.target.value }))}
                    className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500 focus:border-lipia-500 transition-shadow"
                    placeholder="INV-001"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1.5">Description</label>
                  <input
                    type="text"
                    value={stkForm.transaction_desc}
                    onChange={(e) => setStkForm((f) => ({ ...f, transaction_desc: e.target.value }))}
                    className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500 focus:border-lipia-500 transition-shadow"
                    placeholder="Payment for order"
                  />
                </div>
              </div>

              {/* Result / Error Messages */}
              {stkResult && (
                <div className="flex items-start gap-3 p-4 rounded-xl bg-lipia-50 border border-lipia-200 text-sm text-lipia-700">
                  <span className="text-lg leading-none mt-0.5">✅</span>
                  <div>
                    <p className="font-medium">Payment initiated successfully!</p>
                    <p className="text-xs mt-1 font-mono">{stkResult.replace("✅ Payment initiated! ", "")}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setStkResult(null)}
                    className="ml-auto text-lipia-500 hover:text-lipia-700"
                  >
                    ✕
                  </button>
                </div>
              )}
              {stkError && (
                <div className="flex items-start gap-3 p-4 rounded-xl bg-red-50 border border-red-200 text-sm text-red-700">
                  <span className="text-lg leading-none mt-0.5">❌</span>
                  <div>
                    <p className="font-medium">Payment failed</p>
                    <p className="text-xs mt-1">{stkError}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setStkError(null)}
                    className="ml-auto text-red-500 hover:text-red-700"
                  >
                    ✕
                  </button>
                </div>
              )}

              <div className="flex items-center gap-3 pt-1">
                <button
                  type="submit"
                  disabled={stkSubmitting}
                  className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-gradient-to-br from-lipia-500 to-lipia-600 text-white text-sm font-semibold hover:from-lipia-600 hover:to-lipia-700 active:scale-[0.97] disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-150 shadow-md"
                >
                  {stkSubmitting ? (
                    <>
                      <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                      </svg>
                      Sending...
                    </>
                  ) : (
                    <>
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                      </svg>
                      Send STK Push
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => setShowStkPush(false)}
                  className="px-4 py-2.5 rounded-xl border border-zinc-300 text-zinc-600 text-sm font-medium hover:bg-zinc-50 transition-colors"
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>

        {/* ════ Recent Transactions ════ */}
        <div className="bg-white border border-zinc-200 rounded-2xl shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-zinc-100 flex items-center justify-between">
            <div>
              <h2 className="text-lg font-semibold text-zinc-900">Recent Transactions</h2>
              <p className="text-xs text-zinc-500 mt-0.5">Last 5 transactions</p>
            </div>
            <Link
              href="/dashboard/transactions"
              className="text-sm font-medium text-lipia-600 hover:text-lipia-700 transition-colors"
            >
              View all →
            </Link>
          </div>
          {transactions.length === 0 ? (
            <div className="p-10 text-center">
              <div className="text-4xl mb-3">💳</div>
              <h3 className="text-base font-semibold text-zinc-900">No transactions yet</h3>
              <p className="text-sm text-zinc-500 mt-1 max-w-sm mx-auto">
                Start by initiating an STK Push or creating a payment link to collect your first payment.
              </p>
              <button
                onClick={() => setShowStkPush(true)}
                className="mt-4 inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-lipia-50 text-lipia-700 text-sm font-medium hover:bg-lipia-100 transition-colors"
              >
                <span>💳</span>
                Initiate your first payment
              </button>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-zinc-50 text-left">
                    <th className="px-6 py-3 font-medium text-zinc-500 text-xs uppercase tracking-wider">Receipt</th>
                    <th className="px-6 py-3 font-medium text-zinc-500 text-xs uppercase tracking-wider">Amount</th>
                    <th className="px-6 py-3 font-medium text-zinc-500 text-xs uppercase tracking-wider">Phone</th>
                    <th className="px-6 py-3 font-medium text-zinc-500 text-xs uppercase tracking-wider">Status</th>
                    <th className="px-6 py-3 font-medium text-zinc-500 text-xs uppercase tracking-wider">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100">
                  {transactions.map((txn, i) => (
                    <tr
                      key={txn.id}
                      className="hover:bg-zinc-50 transition-colors duration-150"
                      style={{ animationDelay: `${i * 50}ms` }}
                    >
                      <td className="px-6 py-4">
                        <code className="font-mono text-xs text-zinc-700 bg-zinc-50 px-2 py-0.5 rounded-md">
                          {txn.receipt_number || "—"}
                        </code>
                      </td>
                      <td className="px-6 py-4">
                        <span className="font-semibold text-zinc-900 tabular-nums">
                          KES {parseFloat(txn.amount).toLocaleString()}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-zinc-600 font-medium">{txn.phone_number}</td>
                      <td className="px-6 py-4">
                        <StatusBadge status={txn.status} />
                      </td>
                      <td className="px-6 py-4 text-zinc-500 text-xs whitespace-nowrap">
                        <time dateTime={txn.created_at}>
                          {new Date(txn.created_at).toLocaleDateString("en-US", {
                            month: "short",
                            day: "numeric",
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </time>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

      </div>
    </div>
  );
}
