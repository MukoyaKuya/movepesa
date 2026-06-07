'use client';

import { useState, useEffect } from "react";
import { api } from "@/lib/api";

type Transaction = {
  id: string;
  amount: string;
  phone_number: string;
  status: string;
  receipt_number: string;
  account_reference: string;
  transaction_type: string;
  created_at: string;
};

export default function TransactionsPage() {
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    api.getTransactions("?page=1&page_size=50")
      .then((data) => setTransactions(data.results as Transaction[]))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const filtered = filter
    ? transactions.filter(
        (t) =>
          t.status === filter ||
          t.receipt_number?.toLowerCase().includes(filter.toLowerCase()) ||
          t.phone_number.includes(filter)
      )
    : transactions;

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-zinc-900">Transactions</h1>
            <p className="mt-1 text-sm text-zinc-500">View and manage all payment transactions</p>
          </div>
          <input
            type="text"
            placeholder="Filter by status, receipt, or phone..."
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="w-64 rounded-xl border border-zinc-300 px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
          />
        </div>

        <div className="bg-white border border-zinc-200 rounded-2xl shadow-sm overflow-hidden">
          {loading ? (
            <div className="p-12 text-center text-zinc-400">Loading transactions...</div>
          ) : filtered.length === 0 ? (
            <div className="p-12 text-center text-zinc-400">
              {filter ? "No transactions match your filter." : "No transactions yet."}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-zinc-50 text-left">
                    <th className="px-6 py-3 font-medium text-zinc-500">Receipt</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Type</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Amount</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Phone</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Reference</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Status</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100">
                  {filtered.map((txn) => (
                    <tr key={txn.id} className="hover:bg-zinc-50 transition-colors">
                      <td className="px-6 py-4 font-mono text-xs text-zinc-700">
                        {txn.receipt_number || "—"}
                      </td>
                      <td className="px-6 py-4 text-zinc-600 capitalize">
                        {txn.transaction_type?.replace("_", " ")}
                      </td>
                      <td className="px-6 py-4 font-medium text-zinc-900">
                        KES {parseFloat(txn.amount).toLocaleString()}
                      </td>
                      <td className="px-6 py-4 text-zinc-600">{txn.phone_number}</td>
                      <td className="px-6 py-4 text-zinc-600 font-mono text-xs">
                        {txn.account_reference}
                      </td>
                      <td className="px-6 py-4">
                        <span
                          className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium ${
                            txn.status === "success"
                              ? "bg-green-100 text-green-700"
                              : txn.status === "failed"
                              ? "bg-red-100 text-red-700"
                              : txn.status === "cancelled"
                              ? "bg-zinc-100 text-zinc-600"
                              : "bg-yellow-100 text-yellow-700"
                          }`}
                        >
                          {txn.status}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-zinc-500 text-xs whitespace-nowrap">
                        {new Date(txn.created_at).toLocaleString()}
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
