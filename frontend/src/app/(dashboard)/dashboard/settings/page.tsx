'use client';

import { useState, useEffect } from "react";
import { api } from "@/lib/api";

type Profile = {
  id: string;
  email: string;
  username: string;
  company_name: string;
  phone_number: string;
  api_key: string;
  is_verified: boolean;
  monthly_transaction_limit: number;
  created_at: string;
};

export default function SettingsPage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [form, setForm] = useState({ company_name: "", phone_number: "" });

  useEffect(() => {
    api.getProfile()
      .then((data) => {
        const p = data as Profile;
        setProfile(p);
        setForm({ company_name: p.company_name || "", phone_number: p.phone_number || "" });
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setSaved(false);
    try {
      const updated = await api.updateProfile(form) as Profile;
      setProfile(updated);
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch {
      alert("Failed to update profile");
    } finally {
      setSaving(false);
    }
  }

  async function handleRegenerateKey() {
    if (!confirm("Regenerate your API key? The old key will stop working immediately.")) return;
    try {
      const result = await api.regenerateAPIKey();
      alert(result.message);
      api.getProfile().then((data) => setProfile(data as Profile)).catch(() => {});
    } catch {
      alert("Failed to regenerate key");
    }
  }

  if (loading) {
    return (
      <div className="p-12 text-center text-zinc-400">Loading...</div>
    );
  }

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <div className="max-w-3xl mx-auto space-y-8">
        <div>
          <h1 className="text-2xl font-bold text-zinc-900">Settings</h1>
          <p className="mt-1 text-sm text-zinc-500">Manage your account settings</p>
        </div>

        {/* Profile */}
        <div className="bg-white border border-zinc-200 rounded-2xl p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-zinc-900 mb-4">Profile</h2>
          <form onSubmit={handleSave} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-zinc-700 mb-1">Email</label>
              <input
                type="email"
                value={profile?.email || ""}
                disabled
                className="block w-full rounded-xl border border-zinc-200 px-4 py-2.5 text-sm bg-zinc-50 text-zinc-500 cursor-not-allowed"
              />
              <p className="mt-1 text-xs text-zinc-400">Email cannot be changed</p>
            </div>
            <div>
              <label className="block text-sm font-medium text-zinc-700 mb-1">Username</label>
              <input
                type="text"
                value={profile?.username || ""}
                disabled
                className="block w-full rounded-xl border border-zinc-200 px-4 py-2.5 text-sm bg-zinc-50 text-zinc-500 cursor-not-allowed"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-zinc-700 mb-1">Company Name</label>
              <input
                type="text"
                value={form.company_name}
                onChange={(e) => setForm((f) => ({ ...f, company_name: e.target.value }))}
                className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-zinc-700 mb-1">Phone Number</label>
              <input
                type="tel"
                value={form.phone_number}
                onChange={(e) => setForm((f) => ({ ...f, phone_number: e.target.value }))}
                className="block w-full rounded-xl border border-zinc-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-lipia-500"
                placeholder="+254712345678"
              />
            </div>
            <div className="flex items-center gap-4">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center px-6 py-2.5 rounded-xl bg-lipia-500 text-white text-sm font-semibold hover:bg-lipia-600 disabled:opacity-50 transition-all"
              >
                {saving ? "Saving..." : "Save Changes"}
              </button>
              {saved && <span className="text-sm text-green-600">✅ Saved!</span>}
            </div>
          </form>
        </div>

        {/* Account Info */}
        <div className="bg-white border border-zinc-200 rounded-2xl p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-zinc-900 mb-4">Account Info</h2>
          <div className="space-y-3 text-sm">
            <div className="flex justify-between py-2 border-b border-zinc-100">
              <span className="text-zinc-500">Account ID</span>
              <code className="font-mono text-zinc-700">{profile?.id}</code>
            </div>
            <div className="flex justify-between py-2 border-b border-zinc-100">
              <span className="text-zinc-500">Verified</span>
              <span>{profile?.is_verified ? "✅ Yes" : "❌ No"}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-zinc-100">
              <span className="text-zinc-500">Monthly Limit</span>
              <span>{profile?.monthly_transaction_limit} transactions</span>
            </div>
            <div className="flex justify-between py-2">
              <span className="text-zinc-500">Joined</span>
              <span>{profile?.created_at ? new Date(profile.created_at).toLocaleDateString() : ""}</span>
            </div>
          </div>
        </div>

        {/* API Key */}
        <div className="bg-white border border-zinc-200 rounded-2xl p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-zinc-900 mb-2">API Key</h2>
          <p className="text-sm text-zinc-500 mb-4">
            Your API key is used to authenticate API requests. Regenerate it if it has been compromised.
          </p>
          <div className="flex items-center gap-3">
            <code className="flex-1 px-4 py-2.5 bg-zinc-50 border border-zinc-200 rounded-xl text-sm font-mono text-zinc-600">
              {profile?.api_key?.substring(0, 20)}...
            </code>
            <button
              onClick={handleRegenerateKey}
              className="px-4 py-2.5 rounded-xl bg-red-50 text-red-600 text-sm font-medium hover:bg-red-100 transition-colors"
            >
              Regenerate
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
