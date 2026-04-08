'use client';

import { useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Alert, AlertDescription } from '@/components/ui/alert';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Plus } from 'lucide-react';
import { configAPI } from '@/lib/api';

interface Props {
  data: Record<string, any>;
  token: string;
  onUpdate: (data: Record<string, any>) => void;
}

interface NewDomain {
  domain: string;
  label: string;
  tier: number;
}

const TIER_LABELS: Record<string, string> = {
  '1': 'Authoritative',
  '2': 'Curated',
  '3': 'Structured Web',
  '4': 'Unstructured Web',
};

const TIER_COLORS: Record<string, string> = {
  '1': 'bg-green-100 text-green-800',
  '2': 'bg-blue-100 text-blue-800',
  '3': 'bg-amber-100 text-amber-800',
  '4': 'bg-red-100 text-red-800',
};

export default function SourceCatalogEditor({ data, token, onUpdate }: Props) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Multipliers
  const [multipliers, setMultipliers] = useState<Record<string, number>>(() => {
    const m: Record<string, number> = {};
    for (const [tier, info] of Object.entries(data.trust_tiers || {})) {
      m[tier] = (info as any).entity_multiplier;
    }
    return m;
  });

  // Domain tier changes
  const [domainChanges, setDomainChanges] = useState<Record<string, number>>({});

  // New domain additions
  const [newDomains, setNewDomains] = useState<NewDomain[]>([]);
  const [newDomain, setNewDomain] = useState('');
  const [newLabel, setNewLabel] = useState('');
  const [newTier, setNewTier] = useState('3');
  const [addError, setAddError] = useState('');

  const domains = Object.entries(data.domain_trust?.domains || {}).sort(
    ([, a]: [string, any], [, b]: [string, any]) => a.tier - b.tier
  );

  async function saveMultipliers() {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const patch: Record<string, any> = {};
      for (const [tier, mult] of Object.entries(multipliers)) {
        if (mult !== (data.trust_tiers?.[tier] as any)?.entity_multiplier) {
          patch[tier] = { entity_multiplier: mult };
        }
      }
      if (Object.keys(patch).length === 0) {
        setSuccess('No changes to save');
        return;
      }
      const result = await configAPI.patchSourceCatalog(token, {
        trust_tier_multipliers: patch,
      });
      onUpdate(result.data);
      setSuccess('Multipliers saved');
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  function addDomainToList() {
    setAddError('');
    const normalized = newDomain.toLowerCase().replace(/^www\./, '').replace(/\/+$/, '').trim();
    if (!normalized) {
      setAddError('Domain is required');
      return;
    }
    if (!newLabel.trim()) {
      setAddError('Label is required');
      return;
    }
    const existingDomains = data.domain_trust?.domains || {};
    if (existingDomains[normalized] || newDomains.some((d) => d.domain === normalized)) {
      setAddError(`"${normalized}" already exists`);
      return;
    }
    setNewDomains((prev) => [...prev, { domain: normalized, label: newLabel.trim(), tier: parseInt(newTier) }]);
    setNewDomain('');
    setNewLabel('');
    setNewTier('3');
  }

  async function saveDomainChanges() {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const patch: Record<string, any> = {};
      for (const [domain, tier] of Object.entries(domainChanges)) {
        patch[domain] = { tier };
      }
      for (const d of newDomains) {
        patch[d.domain] = { tier: d.tier, label: d.label };
      }
      const result = await configAPI.patchSourceCatalog(token, {
        domain_trust_domains: patch,
      });
      onUpdate(result.data);
      setDomainChanges({});
      setNewDomains([]);
      setSuccess('Domain changes saved');
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  const hasDomainChanges = Object.keys(domainChanges).length > 0 || newDomains.length > 0;
  const changeCount = Object.keys(domainChanges).length + newDomains.length;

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

      {/* Trust Tier Multipliers */}
      <Card className="bg-white border-slate-200">
        <CardHeader className="pb-3">
          <CardTitle className="text-base font-semibold text-slate-900">
            Trust Tier Multipliers
          </CardTitle>
          <p className="text-sm text-slate-500">
            Point multiplier applied to evidence from each trust tier.
            Lower multipliers reduce the scoring impact of less trusted sources.
          </p>
        </CardHeader>
        <CardContent className="space-y-3">
          {Object.entries(data.trust_tiers || {}).map(([tier, info]: [string, any]) => (
            <div key={tier} className="flex items-center gap-3">
              <Badge className={`w-44 justify-center text-xs ${TIER_COLORS[tier] || ''}`}>
                Tier {tier}: {info.label}
              </Badge>
              <Label className="text-xs text-slate-500 w-16">Multiplier</Label>
              <Input
                type="number"
                step="0.05"
                min="0.05"
                max="2"
                value={multipliers[tier] ?? 1}
                onChange={(e) =>
                  setMultipliers((prev) => ({
                    ...prev,
                    [tier]: parseFloat(e.target.value) || 0,
                  }))
                }
                className="w-24 text-sm"
              />
            </div>
          ))}
          <div className="flex justify-end pt-2 border-t border-slate-100">
            <Button size="sm" onClick={saveMultipliers} disabled={saving}>
              {saving ? 'Saving...' : 'Save Multipliers'}
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Domain Trust Tiers */}
      <Card className="bg-white border-slate-200">
        <CardHeader className="pb-3">
          <CardTitle className="text-base font-semibold text-slate-900">
            Domain Trust Map
          </CardTitle>
          <p className="text-sm text-slate-500">
            Assign trust tiers to web domains. Higher tiers give evidence more scoring weight.
          </p>
        </CardHeader>
        <CardContent>
          <div className="border border-slate-200 rounded-md overflow-hidden max-h-96 overflow-y-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 sticky top-0">
                <tr>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">Domain</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-500">Label</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-500 w-48">Tier</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {domains.map(([domain, info]: [string, any]) => {
                  const currentTier = domainChanges[domain] ?? info.tier;
                  const changed = domain in domainChanges;
                  return (
                    <tr key={domain} className={changed ? 'bg-amber-50' : 'hover:bg-slate-50'}>
                      <td className="px-3 py-1.5 font-mono text-xs text-slate-700">{domain}</td>
                      <td className="px-3 py-1.5 text-xs text-slate-500">{info.label}</td>
                      <td className="px-3 py-1.5">
                        <Select
                          value={String(currentTier)}
                          onValueChange={(v) => {
                            const newTier = parseInt(v);
                            if (newTier === info.tier) {
                              setDomainChanges((prev) => {
                                const next = { ...prev };
                                delete next[domain];
                                return next;
                              });
                            } else {
                              setDomainChanges((prev) => ({
                                ...prev,
                                [domain]: newTier,
                              }));
                            }
                          }}
                        >
                          <SelectTrigger className="h-7 text-xs w-44">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            {['1', '2', '3', '4'].map((t) => (
                              <SelectItem key={t} value={t} className="text-xs">
                                {t} - {TIER_LABELS[t]}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {/* Add Domain Form */}
          <div className="mt-4 p-3 border border-dashed border-slate-300 rounded-md space-y-3">
            <p className="text-xs font-medium text-slate-600">Add a new domain</p>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <Label className="text-xs text-slate-500">Domain</Label>
                <Input
                  placeholder="example.gov"
                  value={newDomain}
                  onChange={(e) => setNewDomain(e.target.value)}
                  className="text-sm font-mono"
                />
              </div>
              <div className="flex-1">
                <Label className="text-xs text-slate-500">Label</Label>
                <Input
                  placeholder="Example Government Agency"
                  value={newLabel}
                  onChange={(e) => setNewLabel(e.target.value)}
                  className="text-sm"
                />
              </div>
              <div className="w-48">
                <Label className="text-xs text-slate-500">Tier</Label>
                <Select value={newTier} onValueChange={setNewTier}>
                  <SelectTrigger className="text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {['1', '2', '3', '4'].map((t) => (
                      <SelectItem key={t} value={t} className="text-xs">
                        {t} - {TIER_LABELS[t]}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <Button size="sm" variant="outline" onClick={addDomainToList} className="gap-1">
                <Plus className="w-3.5 h-3.5" />
                Add
              </Button>
            </div>
            {addError && <p className="text-xs text-red-600">{addError}</p>}
            {newDomains.length > 0 && (
              <div className="space-y-1">
                {newDomains.map((d, i) => (
                  <div key={d.domain} className="flex items-center gap-2 text-xs bg-green-50 px-2 py-1 rounded">
                    <span className="font-mono text-green-800">{d.domain}</span>
                    <span className="text-green-600">{d.label}</span>
                    <Badge className={`text-[10px] ${TIER_COLORS[String(d.tier)]}`}>
                      Tier {d.tier}
                    </Badge>
                    <button
                      className="ml-auto text-slate-400 hover:text-red-500"
                      onClick={() => setNewDomains((prev) => prev.filter((_, j) => j !== i))}
                    >
                      &times;
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {hasDomainChanges && (
            <div className="flex items-center justify-between pt-3">
              <span className="text-sm text-amber-600">
                {changeCount} domain(s) changed
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => { setDomainChanges({}); setNewDomains([]); }}
                >
                  Discard
                </Button>
                <Button size="sm" onClick={saveDomainChanges} disabled={saving}>
                  {saving ? 'Saving...' : 'Save Domain Changes'}
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
