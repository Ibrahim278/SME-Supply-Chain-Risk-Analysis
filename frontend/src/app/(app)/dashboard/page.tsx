'use client';

import { useAuth } from '@/lib/auth';

export default function Dashboard() {
  const { user } = useAuth();

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
      <p className="text-slate-600">Welcome, {user?.full_name}.</p>
    </div>
  );
}
