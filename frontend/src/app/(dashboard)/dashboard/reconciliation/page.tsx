'use client';

import { useState, useEffect, useRef } from "react";
import { api, PendingTransaction, ReconciledTransaction, ReconciliationResult } from "@/lib/api";

function formatAge(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  const mins = Math.floor(seconds / 60);
  if (mins < 60) return `${mins}m ${seconds % 60}s`;
  const hours = Math.floor(mins / 60);
  return `${hours}h ${mins % 60}m`;
}

export default function ReconciliationPage() {
  const [pending, setPending] = useState<PendingTransaction[]>([]);
  const [reconciled, setReconciled] = useState<ReconciledTransaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [reconciling, setReconciling] = useState<Record<string, boolean>>({});
  const [results, setResults] = useState<Record<string, ReconciliationResult>>({});
  const [error, setError] = useState<string | null>(null);
  const [reconcilingAll, setReconcilingAll] = useState(false);
  const [bulkMessage, setBulkMessage] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Cleanup polling interval on unmount
  useEffect(() => {
    return () => {
      if (pollRef.current !== null) {
        clearInterval(pollRef.current);
      }
    };
  }, []);

  async function fetchData() {
    setLoading(true);
    try {
      const data = await api.getPendingTransactions();
      setPending(data.pending.results);
      setReconciled(data.reconciled);
    } catch {
      setError("Failed to load reconciliation data");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetchData();
  }, []);

  async function handleReconcile(txnId: string) {
    setReconciling((prev) => ({ ...prev, [txnId]: true }));
    setError(null);
    try {
      const result = await api.reconcileTransaction(txnId);
      setResults((prev) => ({ ...prev, [txnId]: result }));
      // Refresh the list
      const data = await api.getPendingTransactions();
      setPending(data.pending.results);
      setReconciled(data.reconciled);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reconciliation failed");
    } finally {
      setReconciling((prev) => ({ ...prev, [txnId]: false }));
    }
  }

  async function handleReconcileAll() {
    setReconcilingAll(true);
    setBulkMessage(null);
    setError(null);

    try {
      const result = await api.reconcileAll();
      setBulkMessage(result.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bulk reconciliation failed");
      setReconcilingAll(false);
      return;
    }

    // Poll every 3s until no pending transactions remain (max 30 polls = 90s)
    let pollCount = 0;
    const maxPolls = 30;

    const poll = () => {
      api.getPendingTransactions()
        .then((data) => {
          setPending(data.pending.results);
          setReconciled(data.reconciled);
          pollCount++;

          if (data.pending.results.length === 0 || pollCount >= maxPolls) {
            if (pollRef.current !== null) {
              clearInterval(pollRef.current);
              pollRef.current = null;
            }
            setReconcilingAll(false);
            if (data.pending.results.length === 0) {
              setBulkMessage("All transactions reconciled successfully!");
            } else {
              setBulkMessage(
                `Polling complete. ${data.pending.results.length} transaction(s) still pending — will be picked up by the next Celery cycle.`
              );
            }
          }
        })
        .catch(() => {
          if (pollRef.current !== null) {
            clearInterval(pollRef.current);
            pollRef.current = null;
          }
          setReconcilingAll(false);
          setError("Failed to check transaction statuses — refresh the page to see updates.");
        });
    };

    pollRef.current = setInterval(poll, 3000);
    poll(); // Immediate first poll
  }

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-zinc-900">Reconciliation</h1>
            <p className="mt-1 text-sm text-zinc-500">
              Check the status of STK Push transactions that never received a callback
            </p>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={fetchData}
              disabled={loading}
              className="inline-flex items-center px-4 py-2 rounded-xl border border-zinc-300 text-zinc-700 text-sm font-medium hover:bg-zinc-50 disabled:opacity-50 transition-all"
            >
              🔄 Refresh
            </button>
            <button
              onClick={handleReconcileAll}
              disabled={reconcilingAll || pending.length === 0}
              className="inline-flex items-center px-4 py-2 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600 disabled:opacity-50 transition-all"
            >
              {reconcilingAll ? (
                <>
                  <svg className="animate-spin -ml-1 mr-2 h-4 w-4" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                  </svg>
                  Reconciling...
                </>
              ) : (
                `Check All (${pending.length})`
              )}
            </button>
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">
            {error}
          </div>
        )}

        {/* Bulk message */}
        {bulkMessage && (
          <div className="p-3 rounded-lg bg-blue-50 border border-blue-200 text-sm text-blue-700">
            {bulkMessage}
          </div>
        )}

        {/* Info box */}
        {!loading && pending.length > 0 && (
          <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4">
            <div className="flex items-start gap-3">
              <span className="text-lg">⏳</span>
              <div>
                <p className="text-sm font-medium text-amber-800">
                  {pending.length} transaction(s) haven&apos;t received a callback yet
                </p>
                <p className="text-xs text-amber-700 mt-1">
                  Click <strong>Check Status</strong> on any transaction to query the Daraja API and update its status.
                  The automatic reconciliation runs every 3 minutes via Celery Beat.
                </p>
              </div>
            </div>
          </div>
        )}

        {/* Pending Transactions */}
        <div className="bg-white border border-zinc-200 rounded-2xl shadow-sm overflow-hidden">
          {loading ? (
            <div className="p-12 text-center text-zinc-400">
              <svg className="animate-spin h-6 w-6 mx-auto mb-2" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              Loading pending transactions...
            </div>
          ) : pending.length === 0 ? (
            <div className="p-12 text-center">
              <div className="text-4xl mb-3">✅</div>
              <h3 className="text-lg font-semibold text-zinc-900">All caught up!</h3>
              <p className="text-sm text-zinc-500 mt-1">
                No pending transactions need reconciliation.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-zinc-50 text-left">
                    <th className="px-6 py-3 font-medium text-zinc-500">Amount</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Phone</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Reference</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Age</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Attempts</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Status</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Checkout ID</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100">
                  {pending.map((txn) => {
                    const result = results[txn.id];
                    const isReconciling = reconciling[txn.id];

                    return (
                      <tr key={txn.id} className="hover:bg-zinc-50 transition-colors">
                        <td className="px-6 py-4 font-medium text-zinc-900">
                          KES {parseFloat(txn.amount).toLocaleString()}
                        </td>
                        <td className="px-6 py-4 text-zinc-600">{txn.phone_number}</td>
                        <td className="px-6 py-4 font-mono text-xs text-zinc-600">
                          {txn.account_reference}
                        </td>
                        <td className="px-6 py-4 text-zinc-500 whitespace-nowrap">
                          {formatAge(txn.age_seconds)}
                        </td>
                        <td className="px-6 py-4">
                          {(() => {
                            const attempts = txn.reconciliation_attempts;
                            const maxAttempts = 10;
                            const ratio = attempts / maxAttempts;
                            const colorClass =
                              ratio === 0
                                ? "bg-green-100 text-green-700"
                                : ratio <= 0.3
                                ? "bg-green-50 text-green-600"
                                : ratio <= 0.6
                                ? "bg-amber-50 text-amber-700"
                                : ratio < 1
                                ? "bg-red-50 text-red-700"
                                : "bg-zinc-100 text-zinc-500";
                            return (
                              <div className="flex items-center gap-2 group relative">
                                <span
                                  className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-semibold tabular-nums ${colorClass}`}
                                  title={`${attempts} of ${maxAttempts} reconciliation attempts — skipped after ${maxAttempts}`}
                                >
                                  {attempts}
                                  <span className="text-current/50 ml-0.5">/{maxAttempts}</span>
                                </span>
                                {/* Thin progress bar */}
                                <div className="w-12 h-1.5 bg-zinc-100 rounded-full overflow-hidden hidden sm:block">
                                  <div
                                    className={`h-full rounded-full transition-all duration-500 ${
                                      ratio <= 0.3
                                        ? "bg-green-400"
                                        : ratio <= 0.6
                                        ? "bg-amber-400"
                                        : ratio < 1
                                        ? "bg-red-400"
                                        : "bg-zinc-300"
                                    }`}
                                    style={{ width: `${Math.min(ratio * 100, 100)}%` }}
                                  />
                                </div>
                                {/* Tooltip */}
                                <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-2 py-1 rounded-lg bg-zinc-800 text-white text-[10px] leading-tight whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-10 shadow-lg">
                                  {attempts >= maxAttempts
                                    ? "Skipped — max attempts reached"
                                    : attempts === 0
                                    ? "Not yet reconciled — 10 attempts allowed"
                                    : `${maxAttempts - attempts} attempt(s) remaining before skip`}
                                  <div className="absolute top-full left-1/2 -translate-x-1/2 border-4 border-transparent border-t-zinc-800" />
                                </div>
                              </div>
                            );
                          })()}
                        </td>
                        <td className="px-6 py-4">
                          {result ? (
                            <span
                              className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium ${
                                result.status === "success"
                                  ? "bg-green-100 text-green-700"
                                  : result.status === "failed"
                                  ? "bg-red-100 text-red-700"
                                  : "bg-yellow-100 text-yellow-700"
                              }`}
                            >
                              {result.status}
                            </span>
                          ) : (
                            <span className="inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium bg-yellow-100 text-yellow-700">
                              {txn.status}
                            </span>
                          )}
                        </td>
                        <td className="px-6 py-4 font-mono text-xs text-zinc-400 max-w-[140px] truncate" title={txn.checkout_request_id}>
                          {txn.checkout_request_id}
                        </td>
                        <td className="px-6 py-4">
                          {result ? (
                            <div className="text-xs space-y-1 max-w-[200px]">
                              {result.receipt_number && (
                                <p className="text-green-600 font-medium">
                                  🧾 {result.receipt_number}
                                </p>
                              )}
                              <p className={result.status === "success" ? "text-green-600" : "text-red-600"}>
                                {result.message}
                              </p>
                            </div>
                          ) : (
                            <button
                              onClick={() => handleReconcile(txn.id)}
                              disabled={isReconciling}
                              className="inline-flex items-center px-3 py-1.5 rounded-lg bg-lipia-100 text-lipia-700 text-xs font-medium hover:bg-lipia-200 disabled:opacity-50 transition-all"
                            >
                              {isReconciling ? (
                                <>
                                  <svg className="animate-spin -ml-1 mr-1.5 h-3 w-3" viewBox="0 0 24 24">
                                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                                  </svg>
                                  Checking...
                                </>
                              ) : (
                                "🔍 Check Status"
                              )}
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Recently Reconciled Transactions */}
        {!loading && reconciled.length > 0 && (
          <div className="bg-white border border-zinc-200 rounded-2xl shadow-sm overflow-hidden">
            <div className="px-6 py-4 border-b border-zinc-100">
              <h2 className="text-lg font-semibold text-zinc-900">
                🧾 Recently Reconciled
              </h2>
              <p className="text-xs text-zinc-500 mt-0.5">
                Most recent {reconciled.length} resolved transactions
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-zinc-50 text-left">
                    <th className="px-6 py-3 font-medium text-zinc-500">Amount</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Phone</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Reference</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Receipt</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Result</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Attempts</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Reconciled</th>
                    <th className="px-6 py-3 font-medium text-zinc-500">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100">
                  {reconciled.map((txn) => {
                    const isReconciling = reconciling[txn.id];
                    return (
                      <tr key={txn.id} className="hover:bg-zinc-50 transition-colors">
                        <td className="px-6 py-4 font-medium text-zinc-900">
                          KES {parseFloat(txn.amount).toLocaleString()}
                        </td>
                        <td className="px-6 py-4 text-zinc-600">{txn.phone_number}</td>
                        <td className="px-6 py-4 font-mono text-xs text-zinc-600">
                          {txn.account_reference}
                        </td>
                        <td className="px-6 py-4">
                          {txn.receipt_number ? (
                            <span className="font-mono text-xs text-green-600 font-medium">
                              🧾 {txn.receipt_number}
                            </span>
                          ) : (
                            <span className="text-zinc-400">—</span>
                          )}
                        </td>
                        <td className="px-6 py-4">
                          <span
                            className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium ${
                              txn.status === "success"
                                ? "bg-green-100 text-green-700"
                                : "bg-red-100 text-red-700"
                            }`}
                          >
                            {txn.status === "success" ? "✅ Success" : "❌ Failed"}
                          </span>
                          {txn.result_desc && (
                            <p className="text-xs text-zinc-500 mt-0.5 max-w-[180px] truncate" title={txn.result_desc}>
                              {txn.result_desc}
                            </p>
                          )}
                        </td>
                        <td className="px-6 py-4 text-zinc-500">
                          {txn.reconciliation_attempts}
                        </td>
                        <td className="px-6 py-4 text-xs text-zinc-500 whitespace-nowrap">
                          {new Date(txn.reconciled_at).toLocaleString()}
                        </td>
                        <td className="px-6 py-4">
                          {txn.status === "failed" ? (
                            <button
                              onClick={() => handleReconcile(txn.id)}
                              disabled={isReconciling}
                              className="inline-flex items-center px-3 py-1.5 rounded-lg bg-orange-100 text-orange-700 text-xs font-medium hover:bg-orange-200 disabled:opacity-50 transition-all"
                            >
                              {isReconciling ? (
                                <>
                                  <svg className="animate-spin -ml-1 mr-1.5 h-3 w-3" viewBox="0 0 24 24">
                                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                                  </svg>
                                  Checking...
                                </>
                              ) : (
                                "🔍 Check Status"
                              )}
                            </button>
                          ) : (
                            <span className="text-xs text-green-600 font-medium">
                              ✅ Complete
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Info box when empty */}
        {!loading && pending.length === 0 && reconciled.length === 0 && (
          <div className="bg-blue-50 border border-blue-200 rounded-2xl p-5">
            <h3 className="font-semibold text-blue-800">🔄 How Reconciliation Works</h3>
            <ul className="mt-2 text-sm text-blue-700 space-y-1.5 list-disc list-inside">
              <li>When an STK Push is initiated, the system waits for Safaricom&apos;s callback</li>
              <li>If no callback arrives within <strong>2 minutes</strong>, Celery Beat automatically queries the Daraja API</li>
              <li>The reconciliation runs every <strong>3 minutes</strong>, checking up to <strong>200</strong> stale transactions</li>
              <li>Transactions with <strong>10+ failed attempts</strong> are skipped to avoid excessive API calls</li>
              <li>You can also manually check any pending transaction here</li>
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
