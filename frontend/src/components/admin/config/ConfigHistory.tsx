'use client';

import { useState, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { configAPI } from '@/lib/api';

interface AuditEntry {
  id: string;
  config_key: string;
  patch: Record<string, any>;
  snapshot_before: string;
  snapshot_after: string;
  changed_by: string;
  created_at: string;
}

interface Props {
  configKey: string;
  token: string;
}

export default function ConfigHistory({ configKey, token }: Props) {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const data = await configAPI.history(token, configKey);
        setEntries(data);
      } catch {
        // silently handle — history is non-critical
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [configKey, token]);

  if (loading) {
    return (
      <div className="text-sm text-slate-500 py-4 text-center">
        Loading history...
      </div>
    );
  }

  if (entries.length === 0) {
    return (
      <Card className="bg-white border-slate-200">
        <CardContent className="py-6">
          <p className="text-sm text-slate-500 text-center">
            No changes recorded for this configuration.
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="bg-white border-slate-200">
      <CardHeader className="pb-3">
        <CardTitle className="text-base font-semibold text-slate-900">
          Change History
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {entries.map((entry) => {
          const isExpanded = expandedId === entry.id;
          const date = new Date(entry.created_at);
          const patchKeys = Object.keys(entry.patch);

          return (
            <div
              key={entry.id}
              className="border border-slate-200 rounded-md overflow-hidden"
            >
              <button
                className="w-full flex items-center justify-between px-3 py-2 hover:bg-slate-50 text-left"
                onClick={() => setExpandedId(isExpanded ? null : entry.id)}
              >
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-500">
                    {date.toLocaleDateString()} {date.toLocaleTimeString()}
                  </span>
                  <div className="flex gap-1">
                    {patchKeys.slice(0, 3).map((k) => (
                      <Badge key={k} variant="outline" className="text-xs">
                        {k}
                      </Badge>
                    ))}
                    {patchKeys.length > 3 && (
                      <Badge variant="outline" className="text-xs">
                        +{patchKeys.length - 3}
                      </Badge>
                    )}
                  </div>
                </div>
                <span className="text-xs text-slate-400 font-mono">
                  {entry.snapshot_before.slice(0, 8)} → {entry.snapshot_after.slice(0, 8)}
                </span>
              </button>
              {isExpanded && (
                <div className="border-t border-slate-200 px-3 py-2 bg-slate-50">
                  <pre className="text-xs text-slate-700 font-mono whitespace-pre-wrap max-h-48 overflow-y-auto">
                    {JSON.stringify(entry.patch, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}
