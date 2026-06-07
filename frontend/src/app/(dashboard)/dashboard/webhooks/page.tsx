'use client';

import { useState, useEffect } from "react";
import { api } from "@/lib/api";

type Webhook = {
  id: string;
  url: string;
  secret: string;
  is_active: boolean;
  events: string[];
  created_at: string;
};

export default function WebhooksPage() {
  const [webhooks, setWebhooks] = useState<Webhook[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ url: "", events: "payment.completed,payment.failed" });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getWebhooks()
      .then((data) => setWebhooks(data.results as Webhook[]))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const events = form.events.split(",").map((s) => s.trim()).filter(Boolean);
      const newWebhook = await api.createWebhook({ url: form.url, events });
      setWebhooks((prev) => [newWebhook as Webhook, ...prev]);
      setForm({ url: "", events: "payment.completed,payment.failed" });
      setShowForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create webhook");
    }
  }

  async function handleDelete(id: string) {
    if (!confirm("Delete this webhook endpoint?")) return;
    try {
      await api.deleteWebhook(id);
      setWebhooks((prev) => prev.filter((w) => w.id !== id));
    } catch {
      alert("Failed to delete webhook");
    }
  }

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-zinc-900">Webhooks</h1>
            <p className="mt-1 text-sm text-zinc-500">Receive real-time payment notifications</p>
          </div>
          <button
            onClick={() => setShowForm(!showForm)}
            className="inline-flex items-center px-4 py-2 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600 transition-all"
          >
            {showForm ? "✕ Cancel" : "+ Add Webhook"}
          </button>
        </div>

        {showForm && (
          <div className="bg-white border border-zinc-200 rounded-2xl p-6 shadow-sm">
            <h2 className="text-lg font-semibold mb-4">Add Webhook Endpoint</h2>
            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-zinc-700 mb-1">Callback URL *</label>
                <input
                  type="url"
                  required
                  value={form.url}
                  onChange={(e) => setForm((f) => ({ ...f, url: e.target.value }))}
                  className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                  placeholder="https://your-site.com/api/payment-callback"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-zinc-700 mb-1">
                  Events (comma-separated)
                </label>
                <input
                  type="text"
                  value={form.events}
                  onChange={(e) => setForm((f) => ({ ...f, events: e.target.value }))}
                  className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                  placeholder="payment.completed,payment.failed"
                />
                <p className="mt-1 text-xs text-zinc-400">
                  Available events: payment.completed, payment.failed
                </p>
              </div>
              {error && <div className="text-sm text-red-600">{error}</div>}
              <button
                type="submit"
                className="inline-flex items-center px-6 py-2.5 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600"
              >
                Add Webhook
              </button>
            </form>
          </div>
        )}

        <div className="space-y-3">
          {loading ? (
            <div className="p-12 text-center text-zinc-400">Loading...</div>
          ) : webhooks.length === 0 ? (
            <div className="p-12 text-center text-zinc-400 bg-white border border-zinc-200 rounded-2xl">
              No webhooks configured. Add one to receive payment notifications.
            </div>
          ) : (
            webhooks.map((webhook) => (
              <div
                key={webhook.id}
                className="bg-white border border-zinc-200 rounded-2xl p-5 shadow-sm"
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1 min-w-0">
                    <code className="text-sm font-mono text-zinc-700 break-all">{webhook.url}</code>
                    <div className="flex items-center gap-4 mt-2 text-sm text-zinc-500">
                      <span className={webhook.is_active ? "text-green-600" : "text-red-600"}>
                        {webhook.is_active ? "✅ Active" : "❌ Inactive"}
                      </span>
                      <span>Events: {webhook.events.join(", ")}</span>
                    </div>
                  </div>
                  <button
                    onClick={() => handleDelete(webhook.id)}
                    className="px-3 py-1.5 rounded-lg bg-red-50 text-red-600 text-xs font-medium hover:bg-red-100 ml-4"
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
