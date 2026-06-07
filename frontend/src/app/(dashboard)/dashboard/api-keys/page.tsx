'use client';

import { useState, useEffect } from "react";
import { api } from "@/lib/api";
import { getToken } from "@/lib/auth";

type APIKey = {
  id: number;
  name: string;
  key: string;
  is_active: boolean;
  last_used_at: string | null;
  created_at: string;
};

export default function APIKeysPage() {
  const [keys, setKeys] = useState<APIKey[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [newKeyName, setNewKeyName] = useState("");
  const [justCreatedKey, setJustCreatedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getAPIKeys()
      .then((data) => setKeys(data.results as APIKey[]))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const result = await api.createAPIKey(newKeyName);
      setJustCreatedKey((result as any).key);
      setKeys((prev) => [result as APIKey, ...prev]);
      setNewKeyName("");
      setShowForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create key");
    }
  }

  async function handleDelete(id: number) {
    if (!confirm("Delete this API key? This cannot be undone.")) return;
    try {
      await api.deleteAPIKey(id);
      setKeys((prev) => prev.filter((k) => k.id !== id));
    } catch {
      alert("Failed to delete key");
    }
  }

  function copyKey(key: string) {
    navigator.clipboard.writeText(key);
    alert("API key copied!");
  }

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-zinc-900">API Keys</h1>
            <p className="mt-1 text-sm text-zinc-500">Manage API keys for programmatic access</p>
          </div>
          <button
            onClick={() => setShowForm(!showForm)}
            className="inline-flex items-center px-4 py-2 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600 transition-all"
          >
            {showForm ? "✕ Cancel" : "+ New Key"}
          </button>
        </div>

        {showForm && (
          <div className="bg-white border border-zinc-200 rounded-2xl p-6 shadow-sm">
            <h2 className="text-lg font-semibold mb-4">Create API Key</h2>
            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-zinc-700 mb-1">Key Name</label>
                <input
                  type="text"
                  required
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                  placeholder="e.g. Production API Key"
                />
              </div>
              {error && <div className="text-sm text-red-600">{error}</div>}
              <button
                type="submit"
                className="inline-flex items-center px-6 py-2.5 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600"
              >
                Generate Key
              </button>
            </form>
          </div>
        )}

        {justCreatedKey && (
          <div className="bg-yellow-50 border border-yellow-200 rounded-2xl p-5">
            <h3 className="font-semibold text-yellow-800">⚠️ Copy this key now — it won&apos;t be shown again!</h3>
            <div className="mt-3 flex items-center gap-2">
              <code className="flex-1 px-4 py-2.5 bg-white border border-yellow-300 rounded-xl text-sm font-mono break-all">
                {justCreatedKey}
              </code>
              <button
                onClick={() => copyKey(justCreatedKey)}
                className="px-4 py-2.5 rounded-xl bg-yellow-100 text-yellow-800 text-sm font-medium hover:bg-yellow-200"
              >
                Copy
              </button>
            </div>
            <button
              onClick={() => setJustCreatedKey(null)}
              className="mt-3 text-sm text-yellow-700 hover:text-yellow-800"
            >
              Dismiss
            </button>
          </div>
        )}

        <div className="space-y-3">
          {loading ? (
            <div className="p-12 text-center text-zinc-400">Loading...</div>
          ) : keys.length === 0 ? (
            <div className="p-12 text-center text-zinc-400 bg-white border border-zinc-200 rounded-2xl">
              No API keys yet. Create one to get started.
            </div>
          ) : (
            keys.map((apiKey) => (
              <div
                key={apiKey.id}
                className="bg-white border border-zinc-200 rounded-2xl p-5 shadow-sm"
              >
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="font-semibold text-zinc-900">{apiKey.name}</h3>
                    <code className="mt-1 inline-block px-3 py-1 bg-zinc-100 rounded-lg text-xs font-mono text-zinc-600">
                      {apiKey.key.substring(0, 20)}...
                    </code>
                    <div className="flex items-center gap-4 mt-2 text-sm text-zinc-500">
                      <span>{apiKey.is_active ? "✅ Active" : "❌ Inactive"}</span>
                      {apiKey.last_used_at && (
                        <span>Last used: {new Date(apiKey.last_used_at).toLocaleDateString()}</span>
                      )}
                      <span>Created: {new Date(apiKey.created_at).toLocaleDateString()}</span>
                    </div>
                  </div>
                  <button
                    onClick={() => handleDelete(apiKey.id)}
                    className="px-3 py-1.5 rounded-lg bg-red-50 text-red-600 text-xs font-medium hover:bg-red-100 transition-colors"
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Usage Info */}
        <div className="bg-blue-50 border border-blue-200 rounded-2xl p-5">
          <h3 className="font-semibold text-blue-800">🔌 How to use the API</h3>
          <p className="mt-2 text-sm text-blue-700">
            Pass your API key in the Authorization header:
          </p>
          <pre className="mt-2 px-4 py-3 bg-blue-100 rounded-xl text-xs font-mono text-blue-800">
            <code>{`curl -H "Authorization: ApiKey YOUR_API_KEY" \\
     -H "Content-Type: application/json" \\
     https://lipia-online.com/api/payments/stk-push/`}</code>
          </pre>
        </div>
      </div>
    </div>
  );
}
