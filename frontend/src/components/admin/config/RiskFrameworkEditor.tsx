'use client';

import { useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { configAPI } from '@/lib/api';

interface Props {
  data: Record<string, any>;
  token: string;
  onUpdate: (data: Record<string, any>) => void;
}

export default function RiskFrameworkEditor({ data, token, onUpdate }: Props) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Editable state
  const [weights, setWeights] = useState<Record<string, number>>(() => {
    const w: Record<string, number> = {};
    for (const [tid, theme] of Object.entries(data.themes || {})) {
      w[tid] = (theme as any).weight;
    }
    return w;
  });

  const [trafficLight, setTrafficLight] = useState(() => ({
    green: { ...data.traffic_light?.green },
    amber: { ...data.traffic_light?.amber },
    red: { ...data.traffic_light?.red },
  }));

  const weightSum = Object.values(weights).reduce((a, b) => a + b, 0);
  const weightsValid = Math.abs(weightSum - 1.0) < 0.001;

  async function saveWeights() {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const themes: Record<string, any> = {};
      for (const [tid, w] of Object.entries(weights)) {
        if (w !== (data.themes[tid] as any).weight) {
          themes[tid] = { weight: w };
        }
      }
      if (Object.keys(themes).length === 0) {
        setSuccess('No changes to save');
        return;
      }
      const result = await configAPI.patchRiskFramework(token, { themes });
      onUpdate(result.data);
      setSuccess('Weights saved');
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  async function saveTrafficLight() {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const result = await configAPI.patchRiskFramework(token, {
        traffic_light: trafficLight,
      });
      onUpdate(result.data);
      setSuccess('Traffic light bands saved');
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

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

      {/* Theme Weights */}
      <Card className="bg-white border-slate-200">
        <CardHeader className="pb-3">
          <CardTitle className="text-base font-semibold text-slate-900">
            Theme Weights
          </CardTitle>
          <p className="text-sm text-slate-500">
            Control how much each risk theme contributes to the composite score.
            Weights must sum to 1.0.
          </p>
        </CardHeader>
        <CardContent className="space-y-3">
          {Object.entries(data.themes || {}).map(([tid, theme]: [string, any]) => (
            <div key={tid} className="flex items-center gap-3">
              <Badge variant="outline" className="w-10 justify-center text-xs font-mono">
                {tid}
              </Badge>
              <span className="text-sm text-slate-700 w-48 truncate">{theme.name}</span>
              <Input
                type="number"
                step="0.01"
                min="0.01"
                max="1"
                value={weights[tid] ?? 0}
                onChange={(e) =>
                  setWeights((prev) => ({
                    ...prev,
                    [tid]: parseFloat(e.target.value) || 0,
                  }))
                }
                className="w-24 text-sm"
              />
            </div>
          ))}
          <div className="flex items-center justify-between pt-2 border-t border-slate-100">
            <span className="text-sm text-slate-600">
              Sum:{' '}
              <span className={weightsValid ? 'text-green-600 font-medium' : 'text-red-600 font-medium'}>
                {weightSum.toFixed(2)}
              </span>
            </span>
            <Button
              size="sm"
              onClick={saveWeights}
              disabled={saving || !weightsValid}
            >
              {saving ? 'Saving...' : 'Save Weights'}
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Traffic Light Bands */}
      <Card className="bg-white border-slate-200">
        <CardHeader className="pb-3">
          <CardTitle className="text-base font-semibold text-slate-900">
            Traffic Light Bands
          </CardTitle>
          <p className="text-sm text-slate-500">
            Score ranges for green/amber/red classification. Must cover 0-100 with no gaps.
          </p>
        </CardHeader>
        <CardContent className="space-y-3">
          {(['green', 'amber', 'red'] as const).map((color) => (
            <div key={color} className="flex items-center gap-3">
              <Badge
                className={`w-16 justify-center text-xs capitalize ${
                  color === 'green'
                    ? 'bg-green-100 text-green-800 hover:bg-green-100'
                    : color === 'amber'
                      ? 'bg-amber-100 text-amber-800 hover:bg-amber-100'
                      : 'bg-red-100 text-red-800 hover:bg-red-100'
                }`}
              >
                {color}
              </Badge>
              <Label className="text-xs text-slate-500 w-8">Min</Label>
              <Input
                type="number"
                min="0"
                max="100"
                value={trafficLight[color].min}
                onChange={(e) =>
                  setTrafficLight((prev) => ({
                    ...prev,
                    [color]: { ...prev[color], min: parseInt(e.target.value) || 0 },
                  }))
                }
                className="w-20 text-sm"
              />
              <Label className="text-xs text-slate-500 w-8">Max</Label>
              <Input
                type="number"
                min="0"
                max="100"
                value={trafficLight[color].max}
                onChange={(e) =>
                  setTrafficLight((prev) => ({
                    ...prev,
                    [color]: { ...prev[color], max: parseInt(e.target.value) || 0 },
                  }))
                }
                className="w-20 text-sm"
              />
            </div>
          ))}
          <div className="flex justify-end pt-2 border-t border-slate-100">
            <Button size="sm" onClick={saveTrafficLight} disabled={saving}>
              {saving ? 'Saving...' : 'Save Bands'}
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Indicator Scoring (read-only summary + edit) */}
      <Card className="bg-white border-slate-200">
        <CardHeader className="pb-3">
          <CardTitle className="text-base font-semibold text-slate-900">
            Indicator Scoring
          </CardTitle>
          <p className="text-sm text-slate-500">
            Point values for each risk indicator. Indicator IDs and types are fixed.
          </p>
        </CardHeader>
        <CardContent>
          {Object.entries(data.themes || {}).map(([tid, theme]: [string, any]) => (
            <IndicatorTable
              key={tid}
              themeId={tid}
              themeName={theme.name}
              indicators={theme.indicators}
              token={token}
              onUpdate={onUpdate}
              setError={setError}
              setSuccess={setSuccess}
            />
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

function IndicatorTable({
  themeId,
  themeName,
  indicators,
  token,
  onUpdate,
  setError,
  setSuccess,
}: {
  themeId: string;
  themeName: string;
  indicators: any[];
  token: string;
  onUpdate: (data: Record<string, any>) => void;
  setError: (e: string) => void;
  setSuccess: (s: string) => void;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  const [editValue, setEditValue] = useState<number | string>('');
  const [editRange, setEditRange] = useState<[number, number]>([0, 0]);
  const [saving, setSaving] = useState(false);

  async function saveIndicator(indId: string, scoring: any) {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const scoringPatch: Record<string, any> = {};
      if (scoring.type === 'fixed') {
        scoringPatch.points = Number(editValue);
      } else {
        scoringPatch.points_range = editRange;
      }
      const result = await configAPI.patchRiskFramework(token, {
        themes: { [themeId]: { indicators: { [indId]: { scoring: scoringPatch } } } },
      });
      onUpdate(result.data);
      setEditing(null);
      setSuccess(`${indId} updated`);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mb-4">
      <h4 className="text-sm font-medium text-slate-700 mb-2">
        <Badge variant="outline" className="mr-2 text-xs font-mono">{themeId}</Badge>
        {themeName}
      </h4>
      <div className="border border-slate-200 rounded-md overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50">
            <tr>
              <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">Indicator</th>
              <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">Type</th>
              <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">Points</th>
              <th className="px-3 py-2 text-right text-xs font-medium text-slate-500 w-20"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {indicators.map((ind: any) => (
              <tr key={ind.id} className="hover:bg-slate-50">
                <td className="px-3 py-2">
                  <span className="font-mono text-xs text-slate-600">{ind.id}</span>
                  <br />
                  <span className="text-xs text-slate-400">{ind.description}</span>
                </td>
                <td className="px-3 py-2">
                  <Badge variant="outline" className="text-xs">
                    {ind.scoring.type}
                  </Badge>
                </td>
                <td className="px-3 py-2">
                  {editing === ind.id ? (
                    ind.scoring.type === 'fixed' ? (
                      <Input
                        type="number"
                        value={editValue}
                        onChange={(e) => setEditValue(e.target.value)}
                        className="w-20 text-sm"
                      />
                    ) : (
                      <div className="flex items-center gap-1">
                        <Input
                          type="number"
                          value={editRange[0]}
                          onChange={(e) =>
                            setEditRange([parseInt(e.target.value) || 0, editRange[1]])
                          }
                          className="w-16 text-sm"
                        />
                        <span className="text-slate-400">-</span>
                        <Input
                          type="number"
                          value={editRange[1]}
                          onChange={(e) =>
                            setEditRange([editRange[0], parseInt(e.target.value) || 0])
                          }
                          className="w-16 text-sm"
                        />
                      </div>
                    )
                  ) : ind.scoring.type === 'fixed' ? (
                    <span className="font-mono text-slate-800">{ind.scoring.points}</span>
                  ) : (
                    <span className="font-mono text-slate-800">
                      [{ind.scoring.points_range?.[0]}, {ind.scoring.points_range?.[1]}]
                    </span>
                  )}
                </td>
                <td className="px-3 py-2 text-right">
                  {editing === ind.id ? (
                    <div className="flex gap-1 justify-end">
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-7 text-xs"
                        onClick={() => setEditing(null)}
                      >
                        Cancel
                      </Button>
                      <Button
                        size="sm"
                        className="h-7 text-xs"
                        disabled={saving}
                        onClick={() => saveIndicator(ind.id, ind.scoring)}
                      >
                        Save
                      </Button>
                    </div>
                  ) : (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-7 text-xs"
                      onClick={() => {
                        setEditing(ind.id);
                        if (ind.scoring.type === 'fixed') {
                          setEditValue(ind.scoring.points);
                        } else {
                          setEditRange(ind.scoring.points_range || [0, 0]);
                        }
                      }}
                    >
                      Edit
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
