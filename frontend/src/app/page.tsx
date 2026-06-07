import Link from "next/link";

export default function Home() {
  return (
    <div className="flex flex-col min-h-full">
      {/* Header */}
      <header className="border-b border-zinc-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            <Link href="/" className="flex items-center gap-2">
              <div className="w-8 h-8 bg-lipia-500 rounded-lg flex items-center justify-center">
                <span className="text-white font-bold text-sm">L</span>
              </div>
              <span className="font-semibold text-lg text-zinc-900">Lipia Online</span>
            </Link>
            <nav className="flex items-center gap-6">
              <Link
                href="/features"
                className="text-sm font-medium text-zinc-600 hover:text-zinc-900 transition-colors"
              >
                Features
              </Link>
              <Link
                href="/pricing"
                className="text-sm font-medium text-zinc-600 hover:text-zinc-900 transition-colors"
              >
                Pricing
              </Link>
              <Link
                href="/docs"
                className="text-sm font-medium text-zinc-600 hover:text-zinc-900 transition-colors"
              >
                Docs
              </Link>
              <Link
                href="/login"
                className="text-sm font-medium text-zinc-600 hover:text-zinc-900 transition-colors"
              >
                Sign in
              </Link>
              <Link
                href="/signup"
                className="inline-flex items-center px-4 py-2 rounded-lg bg-lipia-500 text-white text-sm font-medium hover:bg-lipia-600 transition-colors"
              >
                Get Started
              </Link>
            </nav>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="flex-1">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-20 lg:py-28">
          <div className="max-w-3xl mx-auto text-center">
            <div className="inline-flex items-center px-3 py-1 rounded-full bg-lipia-50 border border-lipia-200 text-sm text-lipia-700 font-medium mb-6">
              🎉 Now in Beta — Start collecting payments today
            </div>
            <h1 className="text-4xl sm:text-5xl lg:text-6xl font-bold text-zinc-900 tracking-tight leading-tight">
              Accept M-Pesa Payments{" "}
              <span className="text-lipia-500">the Easy Way</span>
            </h1>
            <p className="mt-6 text-lg sm:text-xl text-zinc-600 max-w-2xl mx-auto leading-relaxed">
              Lipia Online simplifies the Safaricom Daraja API so you can start
              collecting M-Pesa payments in minutes — no complex integration required.
            </p>
            <div className="mt-10 flex flex-col sm:flex-row items-center justify-center gap-4">
              <Link
                href="/signup"
                className="inline-flex items-center px-8 py-3 rounded-xl bg-lipia-500 text-white text-base font-semibold hover:bg-lipia-600 transition-all shadow-lg shadow-lipia-200"
              >
                Start Collecting Payments
                <svg className="ml-2 w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 8l4 4m0 0l-4 4m4-4H3" />
                </svg>
              </Link>
              <Link
                href="/docs"
                className="inline-flex items-center px-8 py-3 rounded-xl border border-zinc-300 text-zinc-700 text-base font-medium hover:bg-zinc-50 transition-colors"
              >
                Read the Docs
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Features Grid */}
      <section className="border-t border-zinc-100 bg-zinc-50/50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-20">
          <div className="text-center mb-16">
            <h2 className="text-3xl font-bold text-zinc-900">
              Everything you need to collect payments
            </h2>
            <p className="mt-4 text-lg text-zinc-600">
              No complex setup required. Start accepting payments in minutes.
            </p>
          </div>
          <div className="grid md:grid-cols-3 gap-8">
            {[
              {
                title: "STK Push API",
                description:
                  "Trigger M-Pesa payment prompts directly from your app. Simple REST endpoint, instant response.",
                icon: "⚡",
              },
              {
                title: "Payment Links",
                description:
                  "Create shareable payment links and send them via SMS, email, or social media.",
                icon: "🔗",
              },
              {
                title: "Developer API",
                description:
                  "RESTful API with API key authentication. Full documentation with interactive Swagger UI.",
                icon: "🔌",
              },
              {
                title: "Real-time Webhooks",
                description:
                  "Get instant payment notifications sent to your server. No polling required.",
                icon: "🔔",
              },
              {
                title: "Transaction Dashboard",
                description:
                  "View all payments, filter by date, status, and amount. Export reports as CSV.",
                icon: "📊",
              },
              {
                title: "Secure by Default",
                description:
                  "JWT authentication, API key management, and encrypted callback verification.",
                icon: "🔒",
              },
            ].map((feature) => (
              <div
                key={feature.title}
                className="relative p-8 rounded-2xl bg-white border border-zinc-200 hover:border-lipia-200 hover:shadow-lg transition-all"
              >
                <div className="text-3xl mb-4">{feature.icon}</div>
                <h3 className="text-lg font-semibold text-zinc-900 mb-2">
                  {feature.title}
                </h3>
                <p className="text-zinc-600 text-sm leading-relaxed">
                  {feature.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* API Example */}
      <section className="border-t border-zinc-100">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-20">
          <div className="max-w-4xl mx-auto">
            <div className="text-center mb-12">
              <h2 className="text-3xl font-bold text-zinc-900">
                One API call. That&apos;s it.
              </h2>
              <p className="mt-4 text-lg text-zinc-600">
                Trigger an STK Push to any M-Pesa number with a single POST request.
              </p>
            </div>
            <div className="bg-zinc-900 rounded-2xl overflow-hidden shadow-xl">
              <div className="flex items-center gap-2 px-5 py-3 bg-zinc-800">
                <div className="w-3 h-3 rounded-full bg-red-500" />
                <div className="w-3 h-3 rounded-full bg-yellow-500" />
                <div className="w-3 h-3 rounded-full bg-green-500" />
                <span className="ml-3 text-sm text-zinc-400 font-mono">POST /api/payments/stk-push/</span>
              </div>
              <pre className="p-6 text-sm text-zinc-300 font-mono overflow-x-auto leading-relaxed">
                <code>{`{
  "amount": 1000,
  "phone_number": "254712345678",
  "account_reference": "INV-001",
  "transaction_desc": "Payment for Order #123"
}

// Response
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "requested",
  "checkout_request_id": "ws_CO_040720242300001234",
  "amount": "1000.00",
  "phone_number": "254712345678"
}`}</code>
              </pre>
            </div>
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="border-t border-zinc-100 bg-lipia-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-20 text-center">
          <h2 className="text-3xl font-bold text-zinc-900">
            Ready to start collecting payments?
          </h2>
          <p className="mt-4 text-lg text-zinc-600 max-w-xl mx-auto">
            Join Lipia Online and simplify your M-Pesa payment integration today.
          </p>
          <Link
            href="/signup"
            className="mt-8 inline-flex items-center px-8 py-3 rounded-xl bg-lipia-500 text-white text-base font-semibold hover:bg-lipia-600 transition-all shadow-lg shadow-lipia-200"
          >
            Get Started Free
            <svg className="ml-2 w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 8l4 4m0 0l-4 4m4-4H3" />
            </svg>
          </Link>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-zinc-200 bg-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-2">
              <div className="w-6 h-6 bg-lipia-500 rounded flex items-center justify-center">
                <span className="text-white font-bold text-xs">L</span>
              </div>
              <span className="text-sm text-zinc-500">
                &copy; {new Date().getFullYear()} Lipia Online
              </span>
            </div>
            <div className="flex items-center gap-6 text-sm text-zinc-500">
              <Link href="/docs" className="hover:text-zinc-900 transition-colors">
                API Docs
              </Link>
              <Link href="/privacy" className="hover:text-zinc-900 transition-colors">
                Privacy
              </Link>
              <Link href="/terms" className="hover:text-zinc-900 transition-colors">
                Terms
              </Link>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
