'use client';

import React, { useEffect, useState, useRef, Fragment } from 'react';
import { useParams, useRouter } from 'next/navigation';
import {
  ArrowLeft,
  Loader2,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  RotateCcw,
  ChevronDown,
  ChevronRight,
  Shield,
  Building2,
  Users,
  ExternalLink,
  FileWarning,
  Scale,
  Search,
  MapPin,
  Hash,
  Layers,
  FileText,
  BookOpen,
  AlertCircle,
  BarChart3,
  Building,
  GitBranch,
  UserSearch,
  ShieldAlert,
  UserCheck,
  AlertOctagon,
  CircleCheck,
} from 'lucide-react';
import { useAuth } from '@/lib/auth';
import { assessmentsAPI } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface Assessment {
  id: string;
  run_id: string;
  supplier_name: string;
  country_code: string;
  sector: string;
  status: string;
  scoring_outcome: Record<string, unknown> | null;
  report_markdown: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

interface PipelineEvent {
  event_type: string;
  node_name?: string;
  duration_seconds?: number;
  tool_name?: string;
  error_message?: string;
  findings_count?: number;
  timestamp: number;
}

// --- Results types ---

interface PersonRecord {
  name: string;
  role: string;
  screened: boolean;
  pep_hit: boolean;
  sanctions_hit: boolean;
  interpol_hit: boolean;
  source_refs: string[];
}

interface SubsidiaryRecord {
  name: string;
  entity_type: string | null;
  country: string | null;
}

interface EntityProfile {
  // Identity resolution (pre-compute)
  legal_name: string | null;
  registered_country: string | null;
  registered_country_iso3: string | null;
  lei: string | null;
  registry_id: string | null;
  registry_found: boolean | null;
  resolution_depth: string | null;
  parent_lei: string | null;
  parent_name: string | null;
  // Entity enrichment (identity agent)
  entity_type: string | null;
  sector: string | null;
  ticker: string | null;
  hq_country: string | null;
  hq_address: string | null;
  incorporation_jurisdiction: string | null;
  board_size: number | null;
  executive_officers_count: number | null;
  subsidiaries: SubsidiaryRecord[];
  // People (identity agent)
  directors: PersonRecord[];
  beneficial_owners: PersonRecord[];
  bo_disclosure_expected: boolean | null;
  // Screening (pre-compute)
  sanctions_hits: string[];
  pep_hits: string[];
  shell_risk: boolean | null;
}

interface ThemeAssessment {
  theme_id: string;
  theme_name: string;
  score: number;
  traffic_light: string;
  narrative: string;
}

interface RedFlagSource {
  source_url: string | null;
}

interface RedFlag {
  id: number;
  trigger: string;
  themes: string[];
  evidence: string;
  reasoning: string;
  fired: boolean;
  sources: RedFlagSource[];
}

interface SourceCitation {
  source_id: string;
  source_label: string;
  source_url: string | null;
  source_domain: string | null;
  source_tier?: number;
}

interface ReportJson {
  supplier_name: string;
  supplier_country: string;
  supplier_sector: string;
  assessment_date: string;
  composite_score: number;
  traffic_light: string;
  confidence_grade: string;
  confidence_reasoning: string;
  theme_scores: Record<string, number>;
  theme_assessments: ThemeAssessment[];
  red_flags: RedFlag[];
  edd_required: boolean;
  edd_checklist: string[];
  executive_summary: string;
  key_gaps: string[];
  sources: SourceCitation[];
  requires_verification: Record<string, unknown>[];
}

interface IndicatorFired {
  description: string;
  reasoning: string;
}

interface AssessmentResults {
  report: ReportJson | null;
  entity_profile: EntityProfile | null;
  judgement_reasoning: Record<string, { reasoning: string; [key: string]: unknown }>;
  indicators_fired: Record<string, IndicatorFired[]>;
  research_gaps: string[];
}

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

// Friendly labels for pipeline nodes
const NODE_LABELS: Record<string, string> = {
  pre_compute: 'Preparing data',
  identity: 'Identifying supplier',
  adverse_media: 'Screening media',
  disclosure: 'Checking disclosures',
  scoring: 'Scoring risk',
  gap_filler: 'Filling research gaps',
  narrative: 'Writing report',
};

const STATUS_ICON: Record<string, React.ReactNode> = {
  completed: <CheckCircle2 className="w-5 h-5 text-green-500" />,
  failed: <XCircle className="w-5 h-5 text-red-500" />,
  cancelled: <AlertTriangle className="w-5 h-5 text-amber-500" />,
  running: <Loader2 className="w-5 h-5 text-blue-500 animate-spin" />,
  pending: <Loader2 className="w-5 h-5 text-slate-400 animate-spin" />,
};

const TRAFFIC_LIGHT_COLOR: Record<string, string> = {
  GREEN: 'bg-emerald-500',
  green: 'bg-emerald-500',
  AMBER: 'bg-amber-500',
  amber: 'bg-amber-500',
  RED: 'bg-red-500',
  red: 'bg-red-500',
};

const TRAFFIC_LIGHT_TEXT: Record<string, string> = {
  GREEN: 'text-emerald-700',
  green: 'text-emerald-700',
  AMBER: 'text-amber-700',
  amber: 'text-amber-700',
  RED: 'text-red-700',
  red: 'text-red-700',
};

const TRAFFIC_LIGHT_BG: Record<string, string> = {
  GREEN: 'bg-emerald-50 border-emerald-200',
  green: 'bg-emerald-50 border-emerald-200',
  AMBER: 'bg-amber-50 border-amber-200',
  amber: 'bg-amber-50 border-amber-200',
  RED: 'bg-red-50 border-red-200',
  red: 'bg-red-50 border-red-200',
};

const CONFIDENCE_STYLES: Record<string, string> = {
  A: 'bg-emerald-100 text-emerald-800 border-emerald-300',
  B: 'bg-amber-100 text-amber-800 border-amber-300',
  C: 'bg-red-100 text-red-800 border-red-300',
};

// Score ring SVG constants
const RING_RADIUS = 43;
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS; // ~270.18

// Stroke colors for score ring
const TRAFFIC_LIGHT_STROKE: Record<string, string> = {
  GREEN: '#22c55e',
  green: '#22c55e',
  AMBER: '#f59e0b',
  amber: '#f59e0b',
  RED: '#ef4444',
  red: '#ef4444',
};

// Text colors for score ring labels
const TRAFFIC_LIGHT_LABEL: Record<string, string> = {
  GREEN: 'text-emerald-600',
  green: 'text-emerald-600',
  AMBER: 'text-amber-600',
  amber: 'text-amber-600',
  RED: 'text-red-600',
  red: 'text-red-600',
};

// Confidence grade colors
const CONFIDENCE_STROKE: Record<string, string> = {
  A: '#22c55e',
  B: '#f59e0b',
  C: '#ef4444',
};

const CONFIDENCE_LABEL: Record<string, string> = {
  A: 'text-emerald-600',
  B: 'text-amber-600',
  C: 'text-red-600',
};

// Theme card border/bg based on traffic light
const THEME_CARD_STYLE: Record<string, string> = {
  GREEN: 'border-slate-200',
  green: 'border-slate-200',
  AMBER: 'border-amber-200 bg-amber-50/30',
  amber: 'border-amber-200 bg-amber-50/30',
  RED: 'border-red-200 bg-red-50/30',
  red: 'border-red-200 bg-red-50/30',
};

// Theme score box styles
const THEME_SCORE_BOX: Record<string, string> = {
  GREEN: 'bg-emerald-50 border-emerald-200 text-emerald-600',
  green: 'bg-emerald-50 border-emerald-200 text-emerald-600',
  AMBER: 'bg-amber-100 border-amber-300 text-amber-700',
  amber: 'bg-amber-100 border-amber-300 text-amber-700',
  RED: 'bg-red-100 border-red-300 text-red-700',
  red: 'bg-red-100 border-red-300 text-red-700',
};

// Theme traffic light label badge
const THEME_LABEL_STYLE: Record<string, string> = {
  GREEN: 'text-emerald-600 bg-emerald-50',
  green: 'text-emerald-600 bg-emerald-50',
  AMBER: 'text-amber-700 bg-amber-100',
  amber: 'text-amber-700 bg-amber-100',
  RED: 'text-red-700 bg-red-100',
  red: 'text-red-700 bg-red-100',
};

// Score bar fill color
const SCORE_BAR_FILL: Record<string, string> = {
  GREEN: 'bg-emerald-400',
  green: 'bg-emerald-400',
  AMBER: 'bg-amber-400',
  amber: 'bg-amber-400',
  RED: 'bg-red-400',
  red: 'bg-red-400',
};

// Theme overview mini strip styles
const THEME_STRIP_STYLE: Record<string, { bg: string; border: string; dot: string; score: string }> = {
  GREEN: { bg: 'bg-slate-50', border: 'border-slate-100', dot: 'bg-emerald-400', score: 'text-emerald-600' },
  green: { bg: 'bg-slate-50', border: 'border-slate-100', dot: 'bg-emerald-400', score: 'text-emerald-600' },
  AMBER: { bg: 'bg-amber-50', border: 'border-amber-200', dot: 'bg-amber-400', score: 'text-amber-600' },
  amber: { bg: 'bg-amber-50', border: 'border-amber-200', dot: 'bg-amber-400', score: 'text-amber-600' },
  RED: { bg: 'bg-red-50', border: 'border-red-200', dot: 'bg-red-400', score: 'text-red-600' },
  red: { bg: 'bg-red-50', border: 'border-red-200', dot: 'bg-red-400', score: 'text-red-600' },
};

// Tab definitions
type TabId = 'summary' | 'themes' | 'redflags' | 'entity' | 'sources';

// Tier display config for sources tab
const TIER_CONFIG: Record<number, { label: string; headerBg: string; headerText: string; badgeBg: string; badgeText: string; cardBg: string; cardBorder: string; cardNum: string; cardLabel: string }> = {
  1: { label: 'Authoritative', headerBg: 'bg-indigo-50/50', headerText: 'text-indigo-600', badgeBg: 'bg-indigo-100', badgeText: 'text-indigo-700', cardBg: 'bg-indigo-50', cardBorder: 'border-indigo-200', cardNum: 'text-indigo-700', cardLabel: 'text-indigo-400' },
  2: { label: 'Official', headerBg: 'bg-violet-50/50', headerText: 'text-violet-600', badgeBg: 'bg-violet-100', badgeText: 'text-violet-700', cardBg: 'bg-violet-50', cardBorder: 'border-violet-200', cardNum: 'text-violet-700', cardLabel: 'text-violet-400' },
  3: { label: 'Curated', headerBg: 'bg-purple-50/50', headerText: 'text-purple-600', badgeBg: 'bg-purple-100', badgeText: 'text-purple-700', cardBg: 'bg-purple-50', cardBorder: 'border-purple-200', cardNum: 'text-purple-700', cardLabel: 'text-purple-400' },
  4: { label: 'General', headerBg: 'bg-slate-50/50', headerText: 'text-slate-500', badgeBg: 'bg-slate-100', badgeText: 'text-slate-600', cardBg: 'bg-slate-50', cardBorder: 'border-slate-200', cardNum: 'text-slate-600', cardLabel: 'text-slate-400' },
};


// ---------------------------------------------------------------------------
// Score Ring component
// ---------------------------------------------------------------------------

function ScoreRing({
  value,
  label,
  strokeColor,
  textColorClass,
  subtitle,
  fillRatio,
}: {
  value: string;
  label: string;
  strokeColor: string;
  textColorClass: string;
  subtitle: string;
  fillRatio: number;
}) {
  const dashoffset = RING_CIRCUMFERENCE * (1 - Math.max(0, Math.min(1, fillRatio)));
  return (
    <div className="text-center">
      <div className="relative w-24 h-24" title={label}>
        <svg viewBox="0 0 100 100" className="w-full h-full" style={{ transform: 'rotate(-90deg)' }}>
          <circle
            cx="50" cy="50" r={RING_RADIUS}
            stroke="#e2e8f0" fill="none" strokeWidth="7"
          />
          <circle
            cx="50" cy="50" r={RING_RADIUS}
            stroke={strokeColor} fill="none" strokeWidth="7"
            strokeLinecap="round"
            strokeDasharray={RING_CIRCUMFERENCE}
            strokeDashoffset={dashoffset}
            style={{ transition: 'stroke-dashoffset 0.6s ease' }}
          />
        </svg>
        <div className={`absolute inset-0 flex items-center justify-center text-2xl font-bold leading-none ${textColorClass}`}>
          {value}
        </div>
      </div>
      <span className="text-[10px] text-slate-400 font-medium uppercase tracking-wider mt-1 block">
        {subtitle}
      </span>
    </div>
  );
}


// ---------------------------------------------------------------------------
// Page component
// ---------------------------------------------------------------------------

export default function AssessmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { token, isAdmin } = useAuth();
  const router = useRouter();
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [results, setResults] = useState<AssessmentResults | null>(null);
  const [events, setEvents] = useState<PipelineEvent[]>([]);
  const [completedNodes, setCompletedNodes] = useState<Set<string>>(new Set());
  const [activeNodes, setActiveNodes] = useState<Set<string>>(new Set());
  const [seenNodes, setSeenNodes] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expandedThemes, setExpandedThemes] = useState<Record<string, boolean>>({});
  const [sourcesExpanded, setSourcesExpanded] = useState(false);
  const [activeTab, setActiveTab] = useState<TabId>('summary');
  const [rerunning, setRerunning] = useState(false);
  const eventSourceRef = useRef<EventSource | null>(null);

  // Toggle theme transparency section
  const toggleTheme = (themeId: string) => {
    setExpandedThemes((prev) => ({ ...prev, [themeId]: !prev[themeId] }));
  };

  // Fetch results when completed
  useEffect(() => {
    if (!token || !id || !assessment || assessment.status !== 'completed') return;
    let cancelled = false;
    assessmentsAPI.results(token, id).then((data) => {
      if (!cancelled) setResults(data);
    }).catch(() => {
      // Results fetch failed — page still shows assessment header
    });
    return () => { cancelled = true; };
  }, [token, id, assessment?.status]);

  // SSE + polling lifecycle — all in one effect to avoid stale closures
  useEffect(() => {
    if (!token || !id) return;
    let cancelled = false;
    let pollTimer: ReturnType<typeof setTimeout> | null = null;
    let es: EventSource | null = null;

    const TERMINAL = ['completed', 'failed', 'cancelled'];
    const TERMINAL_EVENTS = new Set(['run_completed', 'run_failed', 'run_cancelled']);

    const doFetch = async () => {
      try {
        const data = await assessmentsAPI.get(token, id);
        if (!cancelled) setAssessment(data);
        return data;
      } catch { return null; }
      finally { if (!cancelled) setLoading(false); }
    };

    const connectSSE = () => {
      if (cancelled) return;
      const url = assessmentsAPI.statusStreamUrl(id, token);
      es = new EventSource(url);
      eventSourceRef.current = es;

      setEvents([]);
      setCompletedNodes(new Set());
      setActiveNodes(new Set());
      setSeenNodes([]);

      const handleEvent = (e: MessageEvent) => {
        if (cancelled) return;
        const event: PipelineEvent = JSON.parse(e.data);
        setEvents((prev) => [...prev, event]);

        if (event.event_type === 'node_started' && event.node_name) {
          setActiveNodes((prev) => new Set(prev).add(event.node_name!));
          setSeenNodes((prev) => prev.includes(event.node_name!) ? prev : [...prev, event.node_name!]);
        }
        if (event.event_type === 'node_completed' && event.node_name) {
          setCompletedNodes((prev) => new Set(prev).add(event.node_name!));
          setActiveNodes((prev) => {
            const next = new Set(prev);
            next.delete(event.node_name!);
            return next;
          });
        }
        if (TERMINAL_EVENTS.has(event.event_type)) {
          es?.close();
          doFetch();
        }
      };

      [
        'assessment_started', 'node_started', 'node_completed',
        'tool_called', 'tool_completed', 'tool_failed',
        'llm_completed', 'run_warning',
        'run_completed', 'run_failed', 'run_cancelled',
      ].forEach((type) => es!.addEventListener(type, handleEvent));

      es.onerror = () => {
        es?.close();
        es = null;
        eventSourceRef.current = null;
        // Reconnect via the poll loop instead of giving up
        if (!cancelled) schedulePoll();
      };
    };

    const poll = async () => {
      if (cancelled) return;
      const data = await doFetch();
      if (cancelled || !data) return;

      if (TERMINAL.includes(data.status)) return; // done

      if (data.status === 'running' && !es) {
        connectSSE();
      } else {
        schedulePoll();
      }
    };

    const schedulePoll = () => {
      if (cancelled) return;
      pollTimer = setTimeout(poll, 2000);
    };

    // Kick off
    poll();

    return () => {
      cancelled = true;
      if (pollTimer) clearTimeout(pollTimer);
      es?.close();
      eventSourceRef.current = null;
    };
  }, [token, id]);

  const handleRerun = async () => {
    if (!token || !assessment) return;
    setRerunning(true);
    try {
      const newAssessment = await assessmentsAPI.create(token, {
        supplier_name: assessment.supplier_name,
        country_code: assessment.country_code,
        sector: assessment.sector,
      });
      router.push(`/assessments/${newAssessment.id}`);
    } catch {
      setError('Failed to create re-run');
      setRerunning(false);
    }
  };

  // ---------------------------------------------------------------------------
  // Derived data
  // ---------------------------------------------------------------------------

  const progress = seenNodes.length > 0 ? (completedNodes.size / seenNodes.length) * 100 : 0;
  const report = results?.report ?? null;
  const entityProfile = results?.entity_profile ?? null;

  // Compute counts for tab badges
  const redThemeCount = report?.theme_assessments.filter(
    (t) => t.traffic_light.toUpperCase() === 'RED'
  ).length ?? 0;
  const firedFlagCount = report?.red_flags.filter((f) => f.fired !== false).length ?? 0;
  const sourceCount = report?.sources.length ?? 0;

  // Group sources by tier
  const sourcesByTier: Record<number, SourceCitation[]> = {};
  if (report) {
    for (const src of report.sources) {
      const tier = src.source_tier ?? 4;
      if (!sourcesByTier[tier]) sourcesByTier[tier] = [];
      sourcesByTier[tier].push(src);
    }
  }
  const tierNumbers = Object.keys(sourcesByTier).map(Number).sort((a, b) => a - b);

  // ---------------------------------------------------------------------------
  // Loading state
  // ---------------------------------------------------------------------------

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-8 h-8 text-indigo-500 animate-spin" />
      </div>
    );
  }

  if (error || !assessment) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" onClick={() => router.push('/assessments')} className="gap-2">
          <ArrowLeft className="w-4 h-4" /> Back
        </Button>
        <p className="text-red-500">{error || 'Assessment not found'}</p>
      </div>
    );
  }

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------

  return (
    <div className="space-y-6">

      {/* Top action bar */}
      {['completed', 'failed', 'cancelled'].includes(assessment.status) && (
        <div className="flex items-center justify-end">
          <Button variant="outline" onClick={handleRerun} disabled={rerunning} className="gap-2">
            {rerunning ? <Loader2 className="w-4 h-4 animate-spin" /> : <RotateCcw className="w-4 h-4" />}
            Rerun Assessment
          </Button>
        </div>
      )}

      {/* ================================================================
          PROGRESS: show for running or when we have replayed history
          ================================================================ */}
      {(assessment.status === 'running' || events.length > 0) && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Pipeline Progress</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <Progress value={progress} className="h-2" />
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {seenNodes.map((node) => {
                const done = completedNodes.has(node);
                const active = activeNodes.has(node);
                return (
                  <div
                    key={node}
                    className={`flex items-center gap-2 px-3 py-2 rounded text-sm ${
                      done
                        ? 'bg-green-50 text-green-700'
                        : active
                          ? 'bg-blue-50 text-blue-700'
                          : 'bg-slate-50 text-slate-400'
                    }`}
                  >
                    {done ? (
                      <CheckCircle2 className="w-4 h-4" />
                    ) : active ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <div className="w-4 h-4 rounded-full border border-slate-300" />
                    )}
                    {NODE_LABELS[node] || node.replace(/_/g, ' ')}
                  </div>
                );
              })}
            </div>

            {/* Live event feed -- admin only */}
            {isAdmin && (
              <div className="max-h-48 overflow-y-auto bg-slate-50 rounded p-3 text-xs font-mono space-y-1">
                {events.slice(-20).map((ev, i) => (
                  <div key={i} className="text-slate-600">
                    <span className="text-slate-400">
                      {new Date(ev.timestamp * 1000).toLocaleTimeString()}
                    </span>{' '}
                    <span className="text-indigo-600">{ev.event_type}</span>
                    {ev.node_name && <span> [{ev.node_name}]</span>}
                    {ev.tool_name && <span> {ev.tool_name}</span>}
                    {ev.duration_seconds != null && (
                      <span className="text-green-600"> ({ev.duration_seconds.toFixed(1)}s)</span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* ================================================================
          FAILED
          ================================================================ */}
      {assessment.status === 'failed' && assessment.error_message && (
        <Card className="border-red-200">
          <CardHeader>
            <CardTitle className="text-lg text-red-700">Assessment Failed</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-red-600 font-mono">{assessment.error_message}</p>
          </CardContent>
        </Card>
      )}

      {/* ================================================================
          COMPLETED: full report UI
          ================================================================ */}
      {assessment.status === 'completed' && (
        <>
          {/* Loading state for results */}
          {!results && (
            <div className="flex items-center justify-center py-12">
              <Loader2 className="w-6 h-6 text-indigo-500 animate-spin mr-3" />
              <span className="text-slate-500">Loading assessment results...</span>
            </div>
          )}

          {results && (
            <>
              {/* ==============================================================
                  SCORE HERO SECTION
                  ============================================================== */}
              <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 sm:p-6">
                <div className="flex flex-col sm:flex-row gap-6 items-start sm:items-center">

                  {/* Left: Name + metadata */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-full px-2 py-0.5">
                        <CheckCircle2 className="w-3 h-3" /> Completed
                      </span>
                      <span className="text-xs text-slate-400">
                        {new Date(assessment.created_at).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })}
                      </span>
                    </div>
                    <h1 className="text-xl sm:text-2xl font-bold text-slate-900 leading-tight mb-2">
                      {assessment.supplier_name}
                    </h1>
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-500">
                      {assessment.country_code && (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="w-3.5 h-3.5 text-slate-400" />
                          <span className="font-medium text-slate-700">{assessment.country_code}</span>
                          {entityProfile?.registered_country && ` ${entityProfile.registered_country}`}
                        </span>
                      )}
                      {(report?.supplier_sector || assessment.sector) && (
                        <span className="inline-flex items-center gap-1">
                          <Building2 className="w-3.5 h-3.5 text-slate-400" />
                          {report?.supplier_sector || assessment.sector}
                        </span>
                      )}
                      {entityProfile?.entity_type && (
                        <span className="inline-flex items-center gap-1">
                          <Building className="w-3.5 h-3.5 text-slate-400" />
                          {entityProfile.entity_type}
                        </span>
                      )}
                      {entityProfile?.ticker && (
                        <span className="inline-flex items-center gap-1">
                          <Hash className="w-3.5 h-3.5 text-slate-400" />
                          {entityProfile.ticker}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Right: Score + Confidence rings */}
                  {report && (
                    <div className="flex items-center gap-5 sm:gap-6 flex-shrink-0">
                      <ScoreRing
                        value={report.composite_score.toFixed(1)}
                        label={`Composite risk score: ${report.composite_score.toFixed(1)} / 100`}
                        strokeColor={TRAFFIC_LIGHT_STROKE[report.traffic_light] || '#94a3b8'}
                        textColorClass={TRAFFIC_LIGHT_LABEL[report.traffic_light] || 'text-slate-600'}
                        subtitle="Score"
                        fillRatio={report.composite_score / 100}
                      />
                      <ScoreRing
                        value={report.confidence_grade}
                        label={`Confidence: ${report.confidence_grade}`}
                        strokeColor={CONFIDENCE_STROKE[report.confidence_grade] || '#94a3b8'}
                        textColorClass={CONFIDENCE_LABEL[report.confidence_grade] || 'text-slate-600'}
                        subtitle="Confidence"
                        fillRatio={report.confidence_grade === 'A' ? 1 : report.confidence_grade === 'B' ? 0.66 : 0.33}
                      />
                    </div>
                  )}
                </div>

                {/* Confidence reasoning */}
                {report?.confidence_reasoning && (
                  <div className="mt-4 pt-3 border-t border-slate-100">
                    <p className="text-xs text-slate-500 leading-relaxed">
                      <span className="font-semibold text-slate-600">
                        Confidence {report.confidence_grade}:
                      </span>{' '}
                      {report.confidence_reasoning}
                    </p>
                  </div>
                )}
              </section>

              {/* ==============================================================
                  TAB BAR
                  ============================================================== */}
              <div>
                <nav className="bg-white rounded-t-xl border border-b-0 border-slate-200 shadow-sm px-5">
                  <div className="flex items-center gap-1 overflow-x-auto -mb-px" role="tablist">
                    {/* Summary tab */}
                    <button
                      role="tab"
                      aria-selected={activeTab === 'summary'}
                      onClick={() => setActiveTab('summary')}
                      className={`relative flex items-center gap-1.5 text-sm font-medium px-3 pt-3 pb-3 whitespace-nowrap transition-colors ${
                        activeTab === 'summary'
                          ? 'text-indigo-600'
                          : 'text-slate-400 hover:text-slate-600'
                      }`}
                    >
                      <FileText className="w-4 h-4" /> Summary
                      {activeTab === 'summary' && (
                        <span className="absolute left-0 right-0 bottom-0 h-0.5 bg-indigo-600 rounded-t" />
                      )}
                    </button>

                    {/* Themes tab */}
                    <button
                      role="tab"
                      aria-selected={activeTab === 'themes'}
                      onClick={() => setActiveTab('themes')}
                      className={`relative flex items-center gap-1.5 text-sm font-medium px-3 pt-3 pb-3 whitespace-nowrap transition-colors ${
                        activeTab === 'themes'
                          ? 'text-indigo-600'
                          : 'text-slate-400 hover:text-slate-600'
                      }`}
                    >
                      <Layers className="w-4 h-4" /> Themes
                      {redThemeCount > 0 && (
                        <span className="inline-flex items-center justify-center min-w-[1.25rem] h-5 px-1.5 rounded-full text-[0.65rem] font-semibold leading-none bg-amber-100 text-amber-700">
                          {redThemeCount}
                        </span>
                      )}
                      {activeTab === 'themes' && (
                        <span className="absolute left-0 right-0 bottom-0 h-0.5 bg-indigo-600 rounded-t" />
                      )}
                    </button>

                    {/* Red Flags tab */}
                    <button
                      role="tab"
                      aria-selected={activeTab === 'redflags'}
                      onClick={() => setActiveTab('redflags')}
                      className={`relative flex items-center gap-1.5 text-sm font-medium px-3 pt-3 pb-3 whitespace-nowrap transition-colors ${
                        activeTab === 'redflags'
                          ? 'text-indigo-600'
                          : 'text-slate-400 hover:text-slate-600'
                      }`}
                    >
                      <AlertTriangle className="w-4 h-4" /> Red Flags
                      {firedFlagCount > 0 && (
                        <span className="inline-flex items-center justify-center min-w-[1.25rem] h-5 px-1.5 rounded-full text-[0.65rem] font-semibold leading-none bg-red-100 text-red-700">
                          {firedFlagCount}
                        </span>
                      )}
                      {activeTab === 'redflags' && (
                        <span className="absolute left-0 right-0 bottom-0 h-0.5 bg-indigo-600 rounded-t" />
                      )}
                    </button>

                    {/* Entity tab */}
                    <button
                      role="tab"
                      aria-selected={activeTab === 'entity'}
                      onClick={() => setActiveTab('entity')}
                      className={`relative flex items-center gap-1.5 text-sm font-medium px-3 pt-3 pb-3 whitespace-nowrap transition-colors ${
                        activeTab === 'entity'
                          ? 'text-indigo-600'
                          : 'text-slate-400 hover:text-slate-600'
                      }`}
                    >
                      <Building className="w-4 h-4" /> Entity
                      {activeTab === 'entity' && (
                        <span className="absolute left-0 right-0 bottom-0 h-0.5 bg-indigo-600 rounded-t" />
                      )}
                    </button>

                    {/* Sources tab */}
                    <button
                      role="tab"
                      aria-selected={activeTab === 'sources'}
                      onClick={() => setActiveTab('sources')}
                      className={`relative flex items-center gap-1.5 text-sm font-medium px-3 pt-3 pb-3 whitespace-nowrap transition-colors ${
                        activeTab === 'sources'
                          ? 'text-indigo-600'
                          : 'text-slate-400 hover:text-slate-600'
                      }`}
                    >
                      <BookOpen className="w-4 h-4" /> Sources
                      {sourceCount > 0 && (
                        <span className="inline-flex items-center justify-center min-w-[1.25rem] h-5 px-1.5 rounded-full text-[0.65rem] font-semibold leading-none bg-slate-100 text-slate-600">
                          {sourceCount}
                        </span>
                      )}
                      {activeTab === 'sources' && (
                        <span className="absolute left-0 right-0 bottom-0 h-0.5 bg-indigo-600 rounded-t" />
                      )}
                    </button>
                  </div>
                </nav>

                {/* ==============================================================
                    TAB PANELS
                    ============================================================== */}
                <div className="bg-white rounded-b-xl border border-t-0 border-slate-200 shadow-sm">

                  {/* ======================== SUMMARY TAB ======================== */}
                  {activeTab === 'summary' && report && (
                    <div className="p-5 sm:p-6 space-y-6">

                      {/* Executive Summary */}
                      <div>
                        <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-3 flex items-center gap-2">
                          <FileText className="w-4 h-4 text-indigo-500" />
                          Executive Summary
                        </h2>
                        <p className="text-sm text-slate-600 leading-relaxed">
                          {report.executive_summary}
                        </p>
                      </div>

                      {/* EDD Callout */}
                      {report.edd_required && (
                        <div className={`rounded-lg border-l-4 p-4 ${
                          report.traffic_light.toUpperCase() === 'RED'
                            ? 'border-red-400 bg-red-50'
                            : 'border-amber-400 bg-amber-50'
                        }`}>
                          <div className="flex items-start gap-3">
                            <div className={`mt-0.5 flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center ${
                              report.traffic_light.toUpperCase() === 'RED'
                                ? 'bg-red-100'
                                : 'bg-amber-100'
                            }`}>
                              <ShieldAlert className={`w-4 h-4 ${
                                report.traffic_light.toUpperCase() === 'RED'
                                  ? 'text-red-600'
                                  : 'text-amber-600'
                              }`} />
                            </div>
                            <div className="flex-1 min-w-0">
                              <h3 className={`text-sm font-semibold mb-2 ${
                                report.traffic_light.toUpperCase() === 'RED'
                                  ? 'text-red-800'
                                  : 'text-amber-800'
                              }`}>
                                Enhanced Due Diligence Required
                              </h3>
                              {report.edd_checklist.length > 0 && (
                                <ul className="space-y-1.5">
                                  {report.edd_checklist.map((item, i) => (
                                    <li key={i} className={`flex items-start gap-2 text-sm ${
                                      report.traffic_light.toUpperCase() === 'RED'
                                        ? 'text-red-700'
                                        : 'text-amber-700'
                                    }`}>
                                      <CircleCheck className={`w-4 h-4 mt-0.5 flex-shrink-0 ${
                                        report.traffic_light.toUpperCase() === 'RED'
                                          ? 'text-red-400'
                                          : 'text-amber-400'
                                      }`} />
                                      {item}
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          </div>
                        </div>
                      )}

                      {/* Key Data Gaps */}
                      {report.key_gaps.length > 0 && (
                        <div>
                          <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-3 flex items-center gap-2">
                            <AlertCircle className="w-4 h-4 text-amber-500" />
                            Key Data Gaps
                          </h2>
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            {report.key_gaps.map((gap, i) => (
                              <div key={i} className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <div className="mt-0.5 flex-shrink-0 w-6 h-6 rounded bg-amber-100 flex items-center justify-center">
                                  <AlertCircle className="w-3.5 h-3.5 text-amber-600" />
                                </div>
                                <p className="text-sm font-medium text-slate-700">{gap}</p>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* Theme Overview Strip */}
                      {report.theme_assessments.length > 0 && (
                        <div>
                          <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-3 flex items-center gap-2">
                            <BarChart3 className="w-4 h-4 text-indigo-500" />
                            Theme Overview
                          </h2>
                          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
                            {report.theme_assessments.map((theme) => {
                              const style = THEME_STRIP_STYLE[theme.traffic_light] || THEME_STRIP_STYLE.GREEN;
                              return (
                                <div
                                  key={theme.theme_id}
                                  className={`flex items-center gap-2 p-2.5 rounded-lg ${style.bg} border ${style.border}`}
                                >
                                  <div className={`w-2 h-2 rounded-full ${style.dot} flex-shrink-0`} />
                                  <span className="text-xs font-medium text-slate-600 truncate">
                                    {theme.theme_name}
                                  </span>
                                  <span className={`ml-auto text-xs font-bold ${style.score}`}>
                                    {theme.score.toFixed(0)}
                                  </span>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {/* ======================== THEMES TAB ======================== */}
                  {activeTab === 'themes' && report && (
                    <div className="p-5 sm:p-6 space-y-4">
                      <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-1 flex items-center gap-2">
                        <Layers className="w-4 h-4 text-indigo-500" />
                        All Themes
                      </h2>
                      <p className="text-xs text-slate-400 mb-4">
                        {report.theme_assessments.length} themes evaluated.{' '}
                        {redThemeCount > 0 && `${redThemeCount} flagged at RED level.`}
                      </p>

                      <div className="space-y-3">
                        {report.theme_assessments.map((theme) => {
                          const isExpanded = expandedThemes[theme.theme_id] ?? false;
                          const indicators = results.indicators_fired[theme.theme_id] ?? [];
                          const judgement = results.judgement_reasoning[theme.theme_id];
                          const hasTransparency = indicators.length > 0 || judgement;

                          return (
                            <div
                              key={theme.theme_id}
                              className={`rounded-lg border p-4 transition-colors hover:bg-slate-50/50 ${
                                THEME_CARD_STYLE[theme.traffic_light] || 'border-slate-200'
                              }`}
                            >
                              {/* Theme header row */}
                              <div className="flex items-center gap-3 mb-2">
                                <div className={`w-10 h-10 rounded-lg border flex items-center justify-center flex-shrink-0 ${
                                  THEME_SCORE_BOX[theme.traffic_light] || 'bg-slate-50 border-slate-200 text-slate-600'
                                }`}>
                                  <span className="text-sm font-bold">{theme.score.toFixed(0)}</span>
                                </div>
                                <div className="flex-1 min-w-0">
                                  <div className="flex items-center gap-2">
                                    <h3 className="text-sm font-semibold text-slate-800">{theme.theme_name}</h3>
                                    <span className={`text-[10px] font-semibold uppercase tracking-wider px-1.5 py-0.5 rounded ${
                                      THEME_LABEL_STYLE[theme.traffic_light] || 'text-slate-600 bg-slate-50'
                                    }`}>
                                      {theme.traffic_light.charAt(0).toUpperCase() + theme.traffic_light.slice(1).toLowerCase()}
                                    </span>
                                  </div>
                                  {/* Score bar */}
                                  <div className="h-1.5 rounded-full bg-slate-200 overflow-hidden w-full max-w-xs mt-1.5">
                                    <div
                                      className={`h-full rounded-full transition-all duration-500 ${
                                        SCORE_BAR_FILL[theme.traffic_light] || 'bg-slate-400'
                                      }`}
                                      style={{ width: `${Math.min(100, theme.score)}%` }}
                                    />
                                  </div>
                                </div>
                                <span className="text-xs text-slate-400 flex-shrink-0">
                                  {theme.score.toFixed(0)} / 100
                                </span>
                              </div>

                              {/* Narrative */}
                              <p className="text-xs text-slate-500 leading-relaxed pl-[52px]">
                                {theme.narrative}
                              </p>

                              {/* Scoring transparency toggle */}
                              {hasTransparency && (
                                <div className="pl-[52px] mt-3">
                                  <button
                                    onClick={() => toggleTheme(theme.theme_id)}
                                    className="flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-700 transition-colors"
                                  >
                                    {isExpanded ? (
                                      <ChevronDown className="w-4 h-4" />
                                    ) : (
                                      <ChevronRight className="w-4 h-4" />
                                    )}
                                    Scoring transparency
                                  </button>

                                  {isExpanded && (
                                    <div className="mt-3 space-y-4 pl-5 border-l-2 border-slate-200">
                                      {indicators.length > 0 && (
                                        <div>
                                          <h4 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-2">
                                            Indicators Fired
                                          </h4>
                                          <div className="space-y-2">
                                            {indicators.map((ind, i) => (
                                              <div key={i} className="bg-slate-50 rounded p-3 text-sm">
                                                <p className="text-slate-700">{ind.description}</p>
                                                {ind.reasoning && (
                                                  <p className="text-slate-500 text-xs mt-1 italic">{ind.reasoning}</p>
                                                )}
                                              </div>
                                            ))}
                                          </div>
                                        </div>
                                      )}
                                      {judgement && (
                                        <div>
                                          <h4 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-2">
                                            Judgement Reasoning
                                          </h4>
                                          <div className="bg-purple-50 rounded p-3 text-sm text-purple-800">
                                            {judgement.reasoning}
                                          </div>
                                        </div>
                                      )}
                                    </div>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* ======================== RED FLAGS TAB ======================== */}
                  {activeTab === 'redflags' && report && (
                    <div className="p-5 sm:p-6 space-y-4">
                      <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-1 flex items-center gap-2">
                        <AlertTriangle className="w-4 h-4 text-red-500" />
                        Red Flags
                      </h2>
                      <p className="text-xs text-slate-400 mb-4">
                        {firedFlagCount} red flag{firedFlagCount !== 1 ? 's' : ''} identified during assessment.
                      </p>

                      {firedFlagCount === 0 ? (
                        <div className="text-center py-8 text-slate-400 text-sm">
                          No red flags were triggered for this assessment.
                        </div>
                      ) : (
                        <div className="space-y-3">
                          {report.red_flags.filter((f) => f.fired !== false).map((flag) => (
                            <div key={flag.id} className="rounded-lg border border-red-200 bg-red-50/40 p-4">
                              <div className="flex items-start gap-3">
                                <div className="mt-0.5 w-8 h-8 rounded-full bg-red-100 flex items-center justify-center flex-shrink-0">
                                  <AlertOctagon className="w-4 h-4 text-red-600" />
                                </div>
                                <div className="flex-1">
                                  <div className="flex items-center gap-2 mb-1 flex-wrap">
                                    <h3 className="text-sm font-semibold text-red-800">{flag.trigger}</h3>
                                    {flag.themes?.map((t, i) => (
                                      <span key={i} className="text-[10px] font-semibold uppercase tracking-wider text-amber-700 bg-amber-100 px-1.5 py-0.5 rounded">
                                        {t}
                                      </span>
                                    ))}
                                  </div>
                                  {flag.evidence && (
                                    <p className="text-xs text-red-700 leading-relaxed">{flag.evidence}</p>
                                  )}
                                  {flag.reasoning && (
                                    <p className="text-xs text-red-600 leading-relaxed mt-1 italic">{flag.reasoning}</p>
                                  )}
                                  {flag.sources?.filter((s) => s.source_url).length > 0 && (
                                    <div className="flex flex-wrap gap-2 mt-2">
                                      {flag.sources.filter((s) => s.source_url).map((s, i) => (
                                        <a
                                          key={i}
                                          href={s.source_url!}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          className="text-xs text-red-600 underline hover:text-red-800"
                                        >
                                          Source
                                        </a>
                                      ))}
                                    </div>
                                  )}
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* ======================== ENTITY TAB ======================== */}
                  {activeTab === 'entity' && (
                    <div className="p-5 sm:p-6 space-y-5">
                      <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-1 flex items-center gap-2">
                        <Building className="w-4 h-4 text-indigo-500" />
                        Entity Profile
                      </h2>

                      {!entityProfile ? (
                        <div className="text-center py-8 text-slate-400 text-sm">
                          No entity profile data available.
                        </div>
                      ) : (
                        <>
                          {/* Company details grid */}
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            {entityProfile.legal_name && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Legal Name</p>
                                <p className="text-sm text-slate-700">{entityProfile.legal_name}</p>
                              </div>
                            )}
                            {entityProfile.registered_country && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Country</p>
                                <p className="text-sm text-slate-700">
                                  {assessment.country_code} ({entityProfile.registered_country})
                                </p>
                              </div>
                            )}
                            {entityProfile.entity_type && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Entity Type</p>
                                <p className="text-sm text-slate-700">{entityProfile.entity_type}</p>
                              </div>
                            )}
                            {entityProfile.sector && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Sector</p>
                                <p className="text-sm text-slate-700">{entityProfile.sector}</p>
                              </div>
                            )}
                            {entityProfile.ticker && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Ticker</p>
                                <p className="text-sm text-slate-700">{entityProfile.ticker}</p>
                              </div>
                            )}
                            {entityProfile.lei && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">LEI</p>
                                <p className="text-sm text-slate-700 font-mono">{entityProfile.lei}</p>
                              </div>
                            )}
                            {entityProfile.hq_address && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">HQ Address</p>
                                <p className="text-sm text-slate-700">{entityProfile.hq_address}</p>
                              </div>
                            )}
                            {entityProfile.incorporation_jurisdiction && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Incorporation</p>
                                <p className="text-sm text-slate-700">{entityProfile.incorporation_jurisdiction}</p>
                              </div>
                            )}
                            {entityProfile.registry_id && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Registry ID</p>
                                <p className="text-sm text-slate-700 font-mono">{entityProfile.registry_id}</p>
                              </div>
                            )}
                            {entityProfile.parent_name && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Parent</p>
                                <p className="text-sm text-slate-700">{entityProfile.parent_name}</p>
                              </div>
                            )}
                            {entityProfile.board_size != null && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Board Size</p>
                                <p className="text-sm text-slate-700">{entityProfile.board_size}</p>
                              </div>
                            )}
                            {entityProfile.executive_officers_count != null && (
                              <div className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider w-28 flex-shrink-0 pt-0.5">Exec Officers</p>
                                <p className="text-sm text-slate-700">{entityProfile.executive_officers_count}</p>
                              </div>
                            )}
                          </div>

                          {/* Shell Risk Warning */}
                          {entityProfile.shell_risk === true && (
                            <div className="rounded-lg border-l-4 border-red-400 bg-red-50 p-4">
                              <div className="flex items-start gap-3">
                                <div className="mt-0.5 flex-shrink-0 w-8 h-8 rounded-full bg-red-100 flex items-center justify-center">
                                  <ShieldAlert className="w-4 h-4 text-red-600" />
                                </div>
                                <div className="flex-1 min-w-0">
                                  <h3 className="text-sm font-semibold text-red-800 mb-1">Shell Risk Detected</h3>
                                  <p className="text-xs text-red-700 leading-relaxed">
                                    This entity has been flagged for potential shell company characteristics.
                                  </p>
                                </div>
                              </div>
                            </div>
                          )}

                          {/* PEP Hits */}
                          {(entityProfile.pep_hits?.length ?? 0) > 0 && (
                            <div className="rounded-lg border-l-4 border-amber-400 bg-amber-50 p-4">
                              <div className="flex items-start gap-3">
                                <div className="mt-0.5 flex-shrink-0 w-8 h-8 rounded-full bg-amber-100 flex items-center justify-center">
                                  <UserCheck className="w-4 h-4 text-amber-600" />
                                </div>
                                <div className="flex-1 min-w-0">
                                  <h3 className="text-sm font-semibold text-amber-800 mb-1">
                                    PEP Hit{entityProfile.pep_hits.length > 1 ? 's' : ''}: {entityProfile.pep_hits.join(', ')}
                                  </h3>
                                </div>
                              </div>
                            </div>
                          )}

                          {/* Sanctions Hits */}
                          {(entityProfile.sanctions_hits?.length ?? 0) > 0 && (
                            <div className="rounded-lg border-l-4 border-red-400 bg-red-50 p-4">
                              <div className="flex items-start gap-3">
                                <div className="mt-0.5 flex-shrink-0 w-8 h-8 rounded-full bg-red-100 flex items-center justify-center">
                                  <ShieldAlert className="w-4 h-4 text-red-600" />
                                </div>
                                <div className="flex-1 min-w-0">
                                  <h3 className="text-sm font-semibold text-red-800 mb-1">
                                    Sanctions Hit{entityProfile.sanctions_hits.length > 1 ? 's' : ''}: {entityProfile.sanctions_hits.join(', ')}
                                  </h3>
                                </div>
                              </div>
                            </div>
                          )}

                          {/* Directors table */}
                          {entityProfile.directors?.length > 0 && (
                            <div>
                              <h3 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-3 flex items-center gap-2">
                                <Users className="w-4 h-4 text-indigo-500" />
                                Directors
                              </h3>
                              <div className="border border-slate-200 rounded-lg overflow-hidden">
                                <table className="w-full text-xs">
                                  <thead className="bg-slate-50">
                                    <tr>
                                      <th className="text-left font-semibold text-slate-500 uppercase tracking-wider px-3 py-2">Name</th>
                                      <th className="text-left font-semibold text-slate-500 uppercase tracking-wider px-3 py-2">Role</th>
                                      <th className="text-left font-semibold text-slate-500 uppercase tracking-wider px-3 py-2">Flags</th>
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-slate-100">
                                    {entityProfile.directors.map((d, i) => (
                                      <tr key={i}>
                                        <td className="px-3 py-2 text-slate-700">{d.name}</td>
                                        <td className="px-3 py-2 text-slate-600">{d.role}</td>
                                        <td className="px-3 py-2">
                                          <div className="flex gap-1">
                                            {d.pep_hit && (
                                              <span className="inline-block bg-red-100 text-red-700 rounded px-1.5 py-0.5 font-semibold text-[10px]">PEP</span>
                                            )}
                                            {d.sanctions_hit && (
                                              <span className="inline-block bg-red-100 text-red-700 rounded px-1.5 py-0.5 font-semibold text-[10px]">Sanctions</span>
                                            )}
                                          </div>
                                        </td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            </div>
                          )}

                          {/* Beneficial Owners */}
                          {entityProfile.beneficial_owners?.length > 0 && (
                            <div>
                              <h3 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-3 flex items-center gap-2">
                                <UserSearch className="w-4 h-4 text-indigo-500" />
                                Beneficial Owners
                              </h3>
                              <div className="space-y-3">
                                {entityProfile.beneficial_owners.map((bo, i) => (
                                  <div key={i} className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100">
                                    <div className="mt-0.5 flex-shrink-0 w-8 h-8 rounded-full bg-indigo-50 border border-indigo-200 flex items-center justify-center">
                                      <Users className="w-4 h-4 text-indigo-600" />
                                    </div>
                                    <div>
                                      <p className="text-sm font-medium text-slate-700">
                                        {bo.name}
                                        {bo.role && (
                                          <span className="text-xs text-slate-400 font-normal ml-1">({bo.role})</span>
                                        )}
                                      </p>
                                      <div className="flex gap-1 mt-1">
                                        {bo.pep_hit && (
                                          <span className="inline-block bg-red-100 text-red-700 rounded px-1.5 py-0.5 font-semibold text-[10px]">PEP</span>
                                        )}
                                        {bo.sanctions_hit && (
                                          <span className="inline-block bg-red-100 text-red-700 rounded px-1.5 py-0.5 font-semibold text-[10px]">Sanctions</span>
                                        )}
                                      </div>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}

                          {/* Subsidiaries table */}
                          {entityProfile.subsidiaries?.length > 0 && (
                            <div>
                              <h3 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-3 flex items-center gap-2">
                                <GitBranch className="w-4 h-4 text-indigo-500" />
                                Subsidiaries
                              </h3>
                              <div className="border border-slate-200 rounded-lg overflow-hidden">
                                <table className="w-full text-xs">
                                  <thead className="bg-slate-50">
                                    <tr>
                                      <th className="text-left font-semibold text-slate-500 uppercase tracking-wider px-3 py-2">Name</th>
                                      <th className="text-center font-semibold text-slate-500 uppercase tracking-wider px-3 py-2 w-16">Country</th>
                                      <th className="text-left font-semibold text-slate-500 uppercase tracking-wider px-3 py-2">Type</th>
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-slate-100">
                                    {entityProfile.subsidiaries.map((sub, i) => (
                                      <tr key={i}>
                                        <td className="px-3 py-2 text-slate-700">{sub.name}</td>
                                        <td className="px-3 py-2 text-center text-slate-600">{sub.country || '-'}</td>
                                        <td className="px-3 py-2 text-slate-600">{sub.entity_type || '-'}</td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  )}

                  {/* ======================== SOURCES TAB ======================== */}
                  {activeTab === 'sources' && report && (
                    <div className="p-5 sm:p-6 space-y-4">
                      <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-1 flex items-center gap-2">
                        <BookOpen className="w-4 h-4 text-indigo-500" />
                        Source Catalog
                      </h2>
                      <p className="text-xs text-slate-400 mb-4">
                        {sourceCount} source{sourceCount !== 1 ? 's' : ''} consulted
                        {tierNumbers.length > 0 && ` across ${tierNumbers.length} trust tier${tierNumbers.length !== 1 ? 's' : ''}`}.
                      </p>

                      {/* Tier breakdown cards */}
                      {tierNumbers.length > 0 && (
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                          {tierNumbers.map((tier) => {
                            const cfg = TIER_CONFIG[tier] || TIER_CONFIG[4];
                            return (
                              <div key={tier} className={`${cfg.cardBg} rounded-lg border ${cfg.cardBorder} p-3 text-center`}>
                                <p className={`text-xl font-bold ${cfg.cardNum}`}>
                                  {sourcesByTier[tier].length}
                                </p>
                                <p className={`text-[10px] uppercase tracking-wider ${cfg.cardLabel} mt-0.5`}>
                                  Tier {tier} &middot; {cfg.label}
                                </p>
                              </div>
                            );
                          })}
                        </div>
                      )}

                      {/* Source list table */}
                      <div className="border border-slate-200 rounded-lg overflow-hidden">
                        <table className="w-full text-xs">
                          <thead className="bg-slate-50">
                            <tr>
                              <th className="text-left font-semibold text-slate-500 uppercase tracking-wider px-3 py-2">Source</th>
                              <th className="text-center font-semibold text-slate-500 uppercase tracking-wider px-3 py-2 w-20">Tier</th>
                              <th className="text-center font-semibold text-slate-500 uppercase tracking-wider px-3 py-2 w-16">Link</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {tierNumbers.map((tier) => {
                              const cfg = TIER_CONFIG[tier] || TIER_CONFIG[4];
                              const sources = sourcesByTier[tier];
                              return (
                                <Fragment key={`tier-${tier}`}>
                                  {/* Tier header row */}
                                  <tr className={cfg.headerBg}>
                                    <td colSpan={3} className={`px-3 py-1.5 text-[10px] font-semibold ${cfg.headerText} uppercase tracking-wider`}>
                                      Tier {tier} — {cfg.label}
                                    </td>
                                  </tr>
                                  {/* Source rows */}
                                  {sources.map((src, i) => (
                                    <tr key={`${src.source_id}-${i}`}>
                                      <td className="px-3 py-2 text-slate-700">{src.source_label}</td>
                                      <td className="px-3 py-2 text-center">
                                        <span className={`inline-block ${cfg.badgeBg} ${cfg.badgeText} rounded px-1.5 py-0.5 font-semibold`}>
                                          T{tier}
                                        </span>
                                      </td>
                                      <td className="px-3 py-2 text-center">
                                        {src.source_url ? (
                                          <a
                                            href={src.source_url}
                                            target="_blank"
                                            rel="noopener noreferrer"
                                            className="text-indigo-500 hover:text-indigo-700"
                                          >
                                            <ExternalLink className="w-3.5 h-3.5 inline-block" />
                                          </a>
                                        ) : (
                                          <span className="text-slate-300">-</span>
                                        )}
                                      </td>
                                    </tr>
                                  ))}
                                </Fragment>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* Footer timestamp */}
              <div className="text-center text-[10px] text-slate-300 uppercase tracking-widest">
                Assessment generated {new Date(assessment.created_at).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })}
              </div>
            </>
          )}
        </>
      )}

      {/* Pending state */}
      {assessment.status === 'pending' && (
        <Card>
          <CardContent className="py-12 text-center text-slate-500">
            <Loader2 className="w-8 h-8 mx-auto mb-3 animate-spin text-indigo-400" />
            <p>Waiting for worker to pick up this assessment...</p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
