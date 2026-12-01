export default function HomePage() {
  const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

  return (
    <main className="min-h-screen flex items-center justify-center bg-slate-50 p-6">
      <div className="max-w-lg w-full rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          Bid Base Platform
        </p>
        <h1 className="mt-2 text-2xl font-bold text-slate-900">
          Governed Procurement Intelligence
        </h1>
        <p className="mt-3 text-sm text-slate-600">
          Frontend workspace initialized. Backend API health target:{" "}
          <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-800">
            {apiUrl}/api/v1/health
          </code>
        </p>
      </div>
    </main>
  );
}
