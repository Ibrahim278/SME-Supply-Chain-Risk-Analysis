'use client';

import Link from 'next/link';
import { Settings } from 'lucide-react';
import { useAuth } from '@/lib/auth';

export default function AdminOverview() {
  const { user } = useAuth();

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-slate-900">Admin Dashboard</h1>
      <p className="text-slate-600">Welcome, {user?.full_name}.</p>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        <Link
          href="/admin/config"
          className="p-6 bg-white border border-slate-200 rounded-lg shadow-sm hover:shadow-md transition-shadow"
        >
          <Settings className="w-8 h-8 text-indigo-600 mb-3" />
          <h2 className="text-lg font-semibold text-slate-900">Pipeline Config</h2>
          <p className="text-sm text-slate-500">Tune risk framework weights, thresholds, and prompts</p>
        </Link>
      </div>
    </div>
  );
}
