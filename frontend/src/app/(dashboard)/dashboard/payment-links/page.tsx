'use client';

import { useState, useEffect } from "react";
import { api } from "@/lib/api";

type PaymentLink = {
  id: string;
  title: string;
  amount: string;
  slug: string;
  url: string;
  is_active: boolean;
  use_count: number;
  max_uses: number;
  created_at: string;
};

export default function PaymentLinksPage() {
  const [links, setLinks] = useState<PaymentLink[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ amount: "", title: "", description: "" });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getPaymentLinks()
      .then((data) => setLinks(data.results as PaymentLink[]))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const newLink = await api.createPaymentLink({
        amount: parseFloat(form.amount),
        title: form.title,
        description: form.description,
      });
      setLinks((prev) => [newLink as PaymentLink, ...prev]);
      setForm({ amount: "", title: "", description: "" });
      setShowForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create link");
    }
  }

  async function handleDelete(id: string) {
    if (!confirm("Delete this payment link?")) return;
    try {
      await api.deletePaymentLink(id);
      setLinks((prev) => prev.filter((l) => l.id !== id));
    } catch {
      alert("Failed to delete link");
    }
  }

  function copyToClipboard(url: string) {
    navigator.clipboard.writeText(url);
    alert("Link copied to clipboard!");
  }

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-zinc-900">Payment Links</h1>
            <p className="mt-1 text-sm text-zinc-500">Create shareable payment links for your customers</p>
          </div>
          <button
            onClick={() => setShowForm(!showForm)}
            className="inline-flex items-center px-4 py-2 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600 transition-all"
          >
            {showForm ? "✕ Cancel" : "+ New Link"}
          </button>
        </div>

        {showForm && (
          <div className="bg-white border border-zinc-200 rounded-2xl p-6 shadow-sm">
            <h2 className="text-lg font-semibold mb-4">Create Payment Link</h2>
            <form onSubmit={handleCreate} className="space-y-4">
              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1">Title *</label>
                  <input
                    type="text"
                    required
                    value={form.title}
                    onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
                    className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                    placeholder="e.g. Website Payment"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-zinc-700 mb-1">Amount (KES) *</label>
                  <input
                    type="number"
                    required
                    min="1"
                    value={form.amount}
                    onChange={(e) => setForm((f) => ({ ...f, amount: e.target.value }))}
                    className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                    placeholder="e.g. 500"
                  />
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-zinc-700 mb-1">Description</label>
                <textarea
                  value={form.description}
                  onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                  className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                  rows={2}
                  placeholder="What is this payment for?"
                />
              </div>
              {error && <div className="text-sm text-red-600">{error}</div>}
              <button
                type="submit"
                className="inline-flex items-center px-6 py-2.5 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600"
              >
                Create Link
              </button>
            </form>
          </div>
        )}

        <div className="grid gap-4">
          {loading ? (
            <div className="p-12 text-center text-zinc-400">Loading...</div>
          ) : links.length === 0 ? (
            <div className="p-12 text-center text-zinc-400 bg-white border border-zinc-200 rounded-2xl">
              No payment links yet. Create your first one!
            </div>
          ) : (
            links.map((link) => (
              <div
                key={link.id}
                className="bg-white border border-zinc-200 rounded-2xl p-5 shadow-sm hover:border-lipia-200 transition-all"
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1 min-w-0">
                    <h3 className="font-semibold text-zinc-900">{link.title}</h3>
                    <p className="text-2xl font-bold text-lipia-600 mt-1">
                      KES {parseFloat(link.amount).toLocaleString()}
                    </p>
                    <div className="flex items-center gap-4 mt-2 text-sm text-zinc-500">
                      <span>Uses: {link.use_count}{link.max_uses > 0 ? ` / ${link.max_uses}` : ""}</span>
                      <span className={link.is_active ? "text-green-600" : "text-red-600"}>
                        {link.is_active ? "Active" : "Inactive"}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 ml-4">
                    <button
                      onClick={() => copyToClipboard(link.url)}
                      className="px-3 py-1.5 rounded-lg bg-zinc-100 text-zinc-700 text-xs font-medium hover:bg-zinc-200 transition-colors"
                    >
                      Copy Link
                    </button>
                    <button
                      onClick={() => handleDelete(link.id)}
                      className="px-3 py-1.5 rounded-lg bg-red-50 text-red-600 text-xs font-medium hover:bg-red-100 transition-colors"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
