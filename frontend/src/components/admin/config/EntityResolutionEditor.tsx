'use client';

import { useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { configAPI } from '@/lib/api';

interface Props {
  data: Record<string, any>;
  token: string;
  onUpdate: (data: Record<string, any>) => void;
}

interface FieldDef {
  path: string[];
  label: string;
  description: string;
  min: number;
  max: number;
}

const FIELDS: FieldDef[] = [
  {
    path: ['thresholds', 'confirmed'],
    label: 'Confirmed Threshold',
    description: 'Minimum score to auto-confirm a match',
    min: 50,
    max: 100,
  },
  {
    path: ['thresholds', 'discard_below'],
    label: 'Discard Below',
    description: 'Minimum score to retain a match candidate',
    min: 50,
    max: 100,
  },
  {
    path: ['screening', 'pep_thresholds', 'confirmed'],
    label: 'PEP Confirmed',
    description: 'Minimum score to confirm a PEP match',
    min: 50,
    max: 100,
  },
  {
    path: ['screening', 'pep_thresholds', 'discard_below'],
    label: 'PEP Discard Below',
    description: 'Minimum score to retain a PEP candidate',
    min: 50,
    max: 100,
  },
  {
    path: ['screening', 'xml_fuzzy_threshold'],
    label: 'XML Fuzzy Threshold',
    description: 'Minimum score for XML fallback sanctions matching',
    min: 50,
    max: 100,
  },
  {
    path: ['disambiguation', 'score_margin'],
    label: 'Disambiguation Margin',
    description: 'Score margin that triggers GLEIF disambiguation',
    min: 1,
    max: 50,
  },
  {
    path: ['max_candidates_per_source'],
    label: 'Max Candidates per Source',
    description: 'Maximum OpenSanctions matches returned per query',
    min: 1,
    max: 50,
  },
  {
    path: ['web_fallback', 'scrape_cap'],
    label: 'Web Fallback Scrape Cap',
    description: 'Max pages to scrape during entity web fallback',
    min: 1,
    max: 20,
  },
];

function getNestedValue(obj: any, path: string[]): any {
  let current = obj;
  for (const key of path) {
    if (current == null) return undefined;
    current = current[key];
  }
  return current;
}

function buildPatch(path: string[], value: number): Record<string, any> {
  if (path.length === 1) return { [path[0]]: value };
  const result: Record<string, any> = {};
  let current = result;
  for (let i = 0; i < path.length - 1; i++) {
    current[path[i]] = {};
    current = current[path[i]];
  }
  current[path[path.length - 1]] = value;
  return result;
}

export default function EntityResolutionEditor({ data, token, onUpdate }: Props) {
  const [values, setValues] = useState<Record<string, number>>(() => {
    const v: Record<string, number> = {};
    for (const field of FIELDS) {
      const key = field.path.join('.');
      v[key] = getNestedValue(data, field.path) ?? 0;
    }
    return v;
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  async function save() {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      // Build patch from changed values only
      let patch: Record<string, any> = {};
      for (const field of FIELDS) {
        const key = field.path.join('.');
        const original = getNestedValue(data, field.path);
        if (values[key] !== original) {
          const fieldPatch = buildPatch(field.path, values[key]);
          // Merge into patch
          patch = deepMergeSimple(patch, fieldPatch);
        }
      }
      if (Object.keys(patch).length === 0) {
        setSuccess('No changes to save');
        return;
      }
      const result = await configAPI.patchEntityResolution(token, patch);
      onUpdate(result.data);
      setSuccess('Entity resolution settings saved');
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

      <Card className="bg-white border-slate-200">
        <CardHeader className="pb-3">
          <CardTitle className="text-base font-semibold text-slate-900">
            Matching & Screening Thresholds
          </CardTitle>
          <p className="text-sm text-slate-500">
            Control sensitivity of entity matching and sanctions screening.
            Higher thresholds = fewer matches, lower false positive rate.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          {FIELDS.map((field) => {
            const key = field.path.join('.');
            return (
              <div key={key} className="grid grid-cols-[1fr_120px] gap-4 items-center">
                <div>
                  <Label className="text-sm font-medium text-slate-700">
                    {field.label}
                  </Label>
                  <p className="text-xs text-slate-400">{field.description}</p>
                </div>
                <Input
                  type="number"
                  min={field.min}
                  max={field.max}
                  value={values[key] ?? 0}
                  onChange={(e) =>
                    setValues((prev) => ({
                      ...prev,
                      [key]: parseInt(e.target.value) || 0,
                    }))
                  }
                  className="text-sm"
                />
              </div>
            );
          })}
          <div className="flex justify-end pt-2 border-t border-slate-100">
            <Button size="sm" onClick={save} disabled={saving}>
              {saving ? 'Saving...' : 'Save Changes'}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

function deepMergeSimple(a: Record<string, any>, b: Record<string, any>): Record<string, any> {
  const result = { ...a };
  for (const key of Object.keys(b)) {
    if (
      typeof b[key] === 'object' &&
      b[key] !== null &&
      !Array.isArray(b[key]) &&
      typeof result[key] === 'object'
    ) {
      result[key] = deepMergeSimple(result[key], b[key]);
    } else {
      result[key] = b[key];
    }
  }
  return result;
}
