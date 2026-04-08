'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Plus,
  Loader2,
  Trash2,
  XCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Search,
} from 'lucide-react';
import { useAuth } from '@/lib/auth';
import { assessmentsAPI } from '@/lib/api';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

interface Assessment {
  id: string;
  run_id: string;
  supplier_name: string;
  country_code: string;
  sector: string;
  status: string;
  traffic_light: string | null;
  confidence_grade: string | null;
  composite_score: number | null;
  theme_scores: Record<string, number> | null;
  red_flag_count: number;
  edd_required: boolean | null;
  created_at: string;
  updated_at: string;
}

// Theme order and short labels for the mini bar chart
const THEMES = [
  { id: 'T1', label: 'Identity' },
  { id: 'T2', label: 'Sanctions' },
  { id: 'T3', label: 'Labour' },
  { id: 'T4', label: 'Environ.' },
  { id: 'T5', label: 'Governance' },
  { id: 'T6', label: 'Country' },
  { id: 'T7', label: 'Disclosure' },
];

function themeBarColor(score: number): string {
  if (score >= 67) return 'bg-red-400';
  if (score >= 34) return 'bg-amber-400';
  return 'bg-emerald-400';
}

function themeTextColor(score: number): string {
  if (score >= 67) return 'text-red-600';
  if (score >= 34) return 'text-amber-600';
  if (score > 0) return 'text-emerald-600';
  return 'text-slate-400';
}

function scoreColor(tl: string | null): string {
  const upper = tl?.toUpperCase();
  if (upper === 'RED') return 'text-red-600';
  if (upper === 'AMBER') return 'text-amber-600';
  if (upper === 'GREEN') return 'text-emerald-600';
  return 'text-slate-900';
}

const TL_DOT: Record<string, string> = {
  GREEN: 'bg-emerald-500 shadow-[0_0_6px_rgba(34,197,94,0.4)]',
  AMBER: 'bg-amber-500 shadow-[0_0_6px_rgba(245,158,11,0.4)]',
  RED: 'bg-red-500 shadow-[0_0_6px_rgba(239,68,68,0.4)]',
};

const CONF_STYLE: Record<string, string> = {
  A: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  B: 'bg-amber-50 text-amber-800 border-amber-200',
  C: 'bg-red-50 text-red-800 border-red-200',
};

const STATUS_BADGE: Record<string, { icon: React.ReactNode; className: string; label: string }> = {
  completed: {
    icon: <CheckCircle2 className="w-3 h-3" />,
    className: 'text-emerald-700 bg-emerald-50 border-emerald-200',
    label: 'Completed',
  },
  running: {
    icon: <span className="w-2 h-2 rounded-full bg-blue-500 inline-block animate-pulse" />,
    className: 'text-blue-700 bg-blue-50 border-blue-200',
    label: 'Running',
  },
  pending: {
    icon: <Clock className="w-3 h-3" />,
    className: 'text-slate-500 bg-slate-50 border-slate-200',
    label: 'Pending',
  },
  failed: {
    icon: <XCircle className="w-3 h-3" />,
    className: 'text-red-700 bg-red-50 border-red-200',
    label: 'Failed',
  },
  cancelled: {
    icon: <XCircle className="w-3 h-3" />,
    className: 'text-amber-700 bg-amber-50 border-amber-200',
    label: 'Cancelled',
  },
};

export default function AssessmentsPage() {
  const { token } = useAuth();
  const router = useRouter();
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');

  // Form state
  const [supplierName, setSupplierName] = useState('');
  const [countryCode, setCountryCode] = useState('');
  const [sector, setSector] = useState('');

  const fetchAssessments = async () => {
    if (!token) return;
    try {
      const data = await assessmentsAPI.list(token);
      setAssessments(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load assessments');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAssessments();
    const interval = setInterval(fetchAssessments, 10000);
    return () => clearInterval(interval);
  }, [token]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setCreating(true);
    setError('');
    try {
      const assessment = await assessmentsAPI.create(token, {
        supplier_name: supplierName,
        country_code: countryCode,
        sector,
      });
      setShowCreate(false);
      setSupplierName('');
      setCountryCode('');
      setSector('');
      router.push(`/assessments/${assessment.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to create assessment');
    } finally {
      setCreating(false);
    }
  };

  const handleCancel = async (id: string) => {
    if (!token) return;
    try {
      await assessmentsAPI.cancel(token, id);
      fetchAssessments();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to cancel');
    }
  };

  const handleDelete = async (id: string) => {
    if (!token) return;
    try {
      await assessmentsAPI.delete(token, id);
      setAssessments((prev) => prev.filter((a) => a.id !== id));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to delete');
    }
  };

  const filtered = assessments.filter(
    (a) =>
      !search ||
      a.supplier_name.toLowerCase().includes(search.toLowerCase()) ||
      a.country_code.toLowerCase().includes(search.toLowerCase()) ||
      a.sector.toLowerCase().includes(search.toLowerCase()),
  );

  const counts = assessments.reduce(
    (acc, a) => {
      acc[a.status] = (acc[a.status] || 0) + 1;
      return acc;
    },
    {} as Record<string, number>,
  );

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-8 h-8 text-indigo-500 animate-spin" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Assessments</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            {assessments.length} assessment{assessments.length !== 1 ? 's' : ''}
            {counts.completed ? ` \u00b7 ${counts.completed} completed` : ''}
            {counts.running ? ` \u00b7 ${counts.running} running` : ''}
            {counts.pending ? ` \u00b7 ${counts.pending} pending` : ''}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search suppliers..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 pr-4 py-2 text-sm bg-white border border-slate-200 rounded-lg w-64 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 transition-all placeholder:text-slate-400"
            />
          </div>
          <Dialog open={showCreate} onOpenChange={setShowCreate}>
            <DialogTrigger asChild>
              <Button className="gap-2">
                <Plus className="w-4 h-4" />
                New Assessment
              </Button>
            </DialogTrigger>
            <DialogContent className="bg-white border-slate-200 shadow-xl sm:max-w-md">
              <DialogHeader>
                <DialogTitle className="text-xl font-bold text-slate-900">New Assessment</DialogTitle>
                <p className="text-sm text-slate-500">Run a risk assessment against a supplier.</p>
              </DialogHeader>
              <form onSubmit={handleCreate} className="space-y-5 pt-2">
                <div className="space-y-1.5">
                  <Label htmlFor="supplier_name" className="text-sm font-medium text-slate-700">Supplier Name</Label>
                  <Input
                    id="supplier_name"
                    value={supplierName}
                    onChange={(e) => setSupplierName(e.target.value)}
                    placeholder="e.g. Acme Corp"
                    className="border-slate-200 focus-visible:ring-indigo-500"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="country_code" className="text-sm font-medium text-slate-700">Country Code (ISO)</Label>
                  <Input
                    id="country_code"
                    value={countryCode}
                    onChange={(e) => setCountryCode(e.target.value.toUpperCase())}
                    placeholder="e.g. CN, BD, VN"
                    className="border-slate-200 focus-visible:ring-indigo-500"
                    maxLength={3}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="sector" className="text-sm font-medium text-slate-700">Sector (optional)</Label>
                  <Input
                    id="sector"
                    value={sector}
                    onChange={(e) => setSector(e.target.value)}
                    placeholder="e.g. Textiles, Electronics"
                    className="border-slate-200 focus-visible:ring-indigo-500"
                  />
                </div>
                {error && <p className="text-sm text-red-500">{error}</p>}
                <Button type="submit" disabled={creating} className="w-full mt-2">
                  {creating && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                  Start Assessment
                </Button>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {error && !showCreate && <p className="text-sm text-red-500">{error}</p>}

      {assessments.length === 0 ? (
        <div className="text-center py-20 text-slate-500">
          <p className="text-lg">No assessments yet</p>
          <p className="text-sm mt-1">Create your first assessment to get started.</p>
        </div>
      ) : (
        <>
          {/* Data table */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  <th className="w-11 px-3 py-2.5 text-center">Risk</th>
                  <th className="px-3 py-2.5 text-left min-w-[220px]">Supplier</th>
                  <th className="px-3 py-2.5 text-left w-20">Country</th>
                  <th className="px-3 py-2.5 text-left w-28">Sector</th>
                  <th className="px-3 py-2.5 text-center whitespace-nowrap">Risk Score</th>
                  <th className="px-3 py-2.5 text-center w-24">Confidence</th>
                  <th className="px-3 py-2.5 text-center w-24">Status</th>
                  <th className="px-3 py-2.5 text-right w-20 pr-4">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((a) => {
                  const tl = a.traffic_light?.toUpperCase() || '';
                  const statusInfo = STATUS_BADGE[a.status] || STATUS_BADGE.pending;
                  const hasScores = a.status === 'completed' && a.theme_scores;

                  return (
                    <tr
                      key={a.id}
                      className="border-b border-slate-100 last:border-b-0 hover:bg-slate-50/60 transition-colors cursor-pointer group"
                      onClick={() => router.push(`/assessments/${a.id}`)}
                    >
                      {/* Traffic light dot */}
                      <td className="px-3 py-3 text-center">
                        <span
                          className={`inline-block w-3 h-3 rounded-full ${
                            TL_DOT[tl] || 'bg-slate-300 opacity-40'
                          }`}
                        />
                      </td>

                      {/* Supplier + date + flags */}
                      <td className="px-3 py-3">
                        <div className="font-semibold text-slate-900 truncate max-w-[280px]">
                          {a.supplier_name}
                        </div>
                        <div className="flex items-center gap-2 mt-0.5">
                          <span className="text-xs text-slate-400">
                            {new Date(a.created_at).toLocaleDateString('en-US', {
                              month: 'short',
                              day: 'numeric',
                              year: 'numeric',
                            })}
                          </span>
                          {a.red_flag_count > 0 && (
                            <span className="flex items-center gap-1 text-xs text-amber-600 font-medium">
                              <AlertTriangle className="w-3 h-3" />
                              {a.red_flag_count} red flag{a.red_flag_count !== 1 ? 's' : ''}
                            </span>
                          )}
                          {a.edd_required && (
                            <span className="text-xs text-red-500 font-medium bg-red-50 px-1.5 py-0.5 rounded">
                              EDD
                            </span>
                          )}
                        </div>
                      </td>

                      {/* Country */}
                      <td className="px-3 py-3">
                        <span className="inline-flex text-xs font-medium text-slate-700 bg-slate-100 px-2 py-0.5 rounded">
                          {a.country_code}
                        </span>
                      </td>

                      {/* Sector */}
                      <td className="px-3 py-3 text-slate-600">{a.sector || '\u2014'}</td>

                      {/* Risk score */}
                      <td className="px-3 py-3 text-center">
                        {a.composite_score !== null && a.composite_score !== undefined ? (
                          <span className={`text-lg font-bold font-mono leading-tight ${scoreColor(a.traffic_light)}`}>
                            {Math.round(a.composite_score)}
                          </span>
                        ) : (
                          <span className="text-lg font-bold text-slate-300 font-mono">{'\u2014'}</span>
                        )}
                      </td>

                      {/* Confidence */}
                      <td className="px-3 py-3 text-center">
                        {a.confidence_grade ? (
                          <span
                            className={`inline-flex text-xs font-bold px-2.5 py-0.5 rounded-full border ${
                              CONF_STYLE[a.confidence_grade] || 'bg-slate-50 text-slate-500 border-slate-200'
                            }`}
                          >
                            {a.confidence_grade}
                          </span>
                        ) : (
                          <span className="text-xs text-slate-300 px-2.5 py-0.5 rounded-full border border-slate-200 bg-slate-50">
                            {'\u2014'}
                          </span>
                        )}
                      </td>

                      {/* Status */}
                      <td className="px-3 py-3 text-center">
                        <span
                          className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full border ${statusInfo.className}`}
                        >
                          {statusInfo.icon}
                          {statusInfo.label}
                        </span>
                      </td>

                      {/* Actions */}
                      <td className="px-3 py-3 text-right pr-4" onClick={(e) => e.stopPropagation()}>
                        <div className="flex items-center justify-end gap-1">
                          {(a.status === 'pending' || a.status === 'running') && (
                            <button
                              onClick={() => handleCancel(a.id)}
                              className="p-1.5 rounded-md hover:bg-amber-50 text-slate-400 hover:text-amber-600 transition-colors"
                              title="Cancel"
                            >
                              <XCircle className="w-4 h-4" />
                            </button>
                          )}
                          {a.status !== 'running' && (
                            <button
                              onClick={() => handleDelete(a.id)}
                              className="p-1.5 rounded-md hover:bg-red-50 text-slate-400 hover:text-red-500 transition-colors"
                              title="Delete"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Footer */}
          <div className="flex justify-end text-xs text-slate-400">
            <span>
              Showing {filtered.length} of {assessments.length}
            </span>
          </div>
        </>
      )}
    </div>
  );
}
