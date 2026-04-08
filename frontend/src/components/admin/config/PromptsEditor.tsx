'use client';

import { useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Textarea } from '@/components/ui/textarea';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { configAPI } from '@/lib/api';

interface Props {
  data: Record<string, any>;
  token: string;
  onUpdate: (data: Record<string, any>) => void;
}

const AGENT_DESCRIPTIONS: Record<string, string> = {
  research: 'Gathers data across all 7 risk themes',
  identity: 'Verifies entity identity, discovers directors/BOs',
  adverse_media: 'Searches for labor, environmental, and corruption allegations',
  disclosure: 'Assesses corporate transparency and policies',
  scoring: 'Scores the supplier across all themes',
  narrative: 'Generates the final risk assessment report',
  gap_filler: 'Fills specific research gaps when confidence is low',
};

function extractPlaceholders(text: string): string[] {
  const matches = text.match(/\{(\w+)\}/g) || [];
  return [...new Set(matches)];
}

export default function PromptsEditor({ data, token, onUpdate }: Props) {
  const [editingAgent, setEditingAgent] = useState<string | null>(null);
  const [editText, setEditText] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  function startEditing(agent: string) {
    const entry = data[agent];
    const text = typeof entry === 'object' ? entry.system : String(entry);
    setEditText(text);
    setEditingAgent(agent);
    setError('');
    setSuccess('');
  }

  async function save() {
    if (!editingAgent) return;
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const result = await configAPI.patchPrompts(token, {
        prompts: { [editingAgent]: editText },
      });
      onUpdate(result.data);
      setEditingAgent(null);
      setSuccess(`${editingAgent} prompt updated`);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  const agents = Object.keys(data).sort();

  return (
    <div className="space-y-6">
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {success && (
        <Alert>
          <AlertDescription className="text-green-700">{success}</AlertDescription>
        </Alert>
      )}

      <Card className="bg-white border-slate-200">
        <CardHeader className="pb-3">
          <CardTitle className="text-base font-semibold text-slate-900">
            Agent Prompts
          </CardTitle>
          <p className="text-sm text-slate-500">
            System prompts for each pipeline agent. Placeholders like{' '}
            <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">{'{supplier_name}'}</code>{' '}
            are substituted at runtime and must be preserved.
          </p>
        </CardHeader>
        <CardContent className="space-y-3">
          {agents.map((agent) => {
            const entry = data[agent];
            const text = typeof entry === 'object' ? entry.system : String(entry);
            const placeholders = extractPlaceholders(text);
            const isEditing = editingAgent === agent;

            return (
              <div
                key={agent}
                className="border border-slate-200 rounded-md overflow-hidden"
              >
                <div className="flex items-center justify-between px-3 py-2 bg-slate-50">
                  <div className="flex items-center gap-2">
                    <Badge variant="outline" className="text-xs font-mono">
                      {agent}
                    </Badge>
                    <span className="text-xs text-slate-500">
                      {AGENT_DESCRIPTIONS[agent] || ''}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    {placeholders.length > 0 && (
                      <span className="text-xs text-slate-400">
                        {placeholders.length} placeholder(s)
                      </span>
                    )}
                    {!isEditing && (
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-7 text-xs"
                        onClick={() => startEditing(agent)}
                      >
                        Edit
                      </Button>
                    )}
                  </div>
                </div>

                {isEditing ? (
                  <div className="p-3 space-y-3">
                    {placeholders.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        <span className="text-xs text-slate-500">Required:</span>
                        {placeholders.map((p) => (
                          <Badge
                            key={p}
                            variant="outline"
                            className={`text-xs ${
                              editText.includes(p)
                                ? 'bg-green-50 text-green-700 border-green-200'
                                : 'bg-red-50 text-red-700 border-red-200'
                            }`}
                          >
                            {p}
                          </Badge>
                        ))}
                      </div>
                    )}
                    <Textarea
                      value={editText}
                      onChange={(e) => setEditText(e.target.value)}
                      rows={12}
                      className="font-mono text-xs"
                    />
                    <div className="flex justify-end gap-2">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setEditingAgent(null)}
                      >
                        Cancel
                      </Button>
                      <Button size="sm" onClick={save} disabled={saving}>
                        {saving ? 'Saving...' : 'Save Prompt'}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="px-3 py-2 max-h-24 overflow-hidden">
                    <p className="text-xs text-slate-500 font-mono whitespace-pre-wrap line-clamp-3">
                      {text.slice(0, 300)}
                      {text.length > 300 ? '...' : ''}
                    </p>
                  </div>
                )}
              </div>
            );
          })}
        </CardContent>
      </Card>
    </div>
  );
}
