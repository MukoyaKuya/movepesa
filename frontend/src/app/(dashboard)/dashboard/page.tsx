'use client';

import { useState, useEffect } from "react";
import { api } from "@/lib/api";

type Transaction = {
  id: string;
  amount: string;
  phone_number: string;
  status: string;
  receipt_number: string;
  created_at: string;
};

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

    try {
      const data = await api.stkPush({
        amount: parseFloat(stkForm.amount),
        phone_number: stkForm.phone_number,
        account_reference: stkForm.account_reference,
        transaction_desc: stkForm.transaction_desc,
      });
      setStkResult(`✅ Payment initiated! Checkout ID: ${(data as any).checkout_request_id}`);
      setStkForm({ amount: "", phone_number: "", account_reference: "", transaction_desc: "Payment" });
      // Refresh transactions
      api.getTransactions("?page=1&page_size=5").then((d) => setTransactions(d.results as Transaction[])).catch(() => {});
    } catch (err) {
      setStkError(err instanceof Error ? err.message : "Payment failed");
    }
  }

  const stats = [
    { label: "Total Transactions", value: transactions.length.toString(), icon: "💳" },
    { label: "Successful", value: transactions.filter((t) => t.status === "success").length.toString(), icon: "✅" },
    { label: "Pending", value: transactions.filter((t) => t.status === "pending" || t.status === "requested").length.toString(), icon: "⏳" },
    { label: "Failed", value: transactions.filter((t) => t.status === "failed").length.toString(), icon: "❌" },
  ];

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <div className="max-w-5xl mx-auto space-y-8">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-zinc-900">Dashboard</h1>
            <p className="mt-1 text-sm text-zinc-500">Your payment overview</p>
          </div>
          <button
            onClick={() => setShowStkPush(!showStkPush)}
            className="inline-flex items-center px-4 py-2 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600 transition-all"
          >
            {showStkPush ? "✕ Close" : "+ New Payment"}
          </button>
        </div>

        {/* STK Push Form */}
        {showStkPush && (
          <div className="bg-white border border-zinc-200 rounded-2xl p-6 shadow-sm">
            <h2 className="text-lg font-semibold text-zinc-900 mb-4">Initiate STK Push</h2>
            <form onSubmit={handleStkPush} className="space-y-4">
              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1">Amount (KES)</label>
                  <input
                    type="number"
                    required
                    min="1"
                    value={stkForm.amount}
                    onChange={(e) => setStkForm((f) => ({ ...f, amount: e.target.value }))}
                    className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                    placeholder="e.g. 1000"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1">Phone Number</label>
                  <input
                    type="tel"
                    required
                    value={stkForm.phone_number}
                    onChange={(e) => setStkForm((f) => ({ ...f, phone_number: e.target.value }))}
                    className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                    placeholder="254712345678"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1">Account Reference</label>
                  <input
                    type="text"
                    required
                    value={stkForm.account_reference}
                    onChange={(e) => setStkForm((f) => ({ ...f, account_reference: e.target.value }))}
                    className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                    placeholder="INV-001"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1">Description</label>
                  <input
                    type="text"
                    value={stkForm.transaction_desc}
                    onChange={(e) => setStkForm((f) => ({ ...f, transaction_desc: e.target.value }))}
                    className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                    placeholder="Payment for order"
                  />
                </div>
              </div>

              {stkResult && (
                <div className="p-3 rounded-lg bg-green-50 border border-green-200 text-sm text-green-700">
                  {stkResult}
                </div>
              )}
              {stkError && (
                <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">
                  {stkError}
                </div>
              )}

              <button
                type="submit"
                className="inline-flex items-center px-6 py-2.5 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600 transition-all"
              >
                Send STK Push
              </button>
            </form>
          </div>
        )}

        {/* Stats */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {stats.map((stat) => (
            <div
              key={stat.label}
              className="bg-white border border-zinc-200 rounded-2xl p-5 shadow-sm"
            >
              <div className="text-2xl mb-2">{stat.icon}</div>
              <div className="text-2xl font-bold text-zinc-900">{stat.value}</div>
              <div className="text-sm text-zinc-500 mt-1">{stat.label}</div>
            </div>
          ))}
        </div>

        {/* Recent Transactions */}
        <div className="bg-white border border-zinc-200 rounded-2xl shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-zinc-100">
            <h2 className="text-lg font-semibold text-zinc-900">Recent Transactions</h2>
          </div>
          {loading ? (
            <div className="p-8 text-center text-zinc-400">Loading...</div>
          ) : transactions.length === 0 ? (
            <div className="p-8 text-center text-zinc-400">
              No transactions yet. Start by initiating an STK Push!
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-zinc-50 text-left">
                    <th className="px-6 py-3 font-medium text-zinc-500">Receipt</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Amount</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Phone</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Status</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100">
                  {transactions.map((txn) => (
                    <tr key={txn.id} className="hover:bg-zinc-50 transition-colors">
                      <td className="px-6 py-4 font-mono text-xs text-zinc-700">
                        {txn.receipt_number || "—"}
                      </td>
                      <td className="px-6 py-4 font-medium text-zinc-900">
                        KES {parseFloat(txn.amount).toLocaleString()}
                      </td>
                      <td className="px-6 py-4 text-zinc-600">{txn.phone_number}</td>
                      <td className="px-6 py-4">
                        <span
                          className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium ${
                            txn.status === "success"
                              ? "bg-green-100 text-green-700"
                              : txn.status === "failed"
                              ? "bg-red-100 text-red-700"
                              : "bg-yellow-100 text-yellow-700"
                          }`}
                        >
                          {txn.status}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-zinc-500 text-xs">
                        {new Date(txn.created_at).toLocaleDateString()}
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
