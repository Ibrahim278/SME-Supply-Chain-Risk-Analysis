'use client';

import { useState, useEffect, useCallback } from 'react';
import { useAuth } from '@/lib/auth';
import { configAPI } from '@/lib/api';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Button } from '@/components/ui/button';
import { Alert, AlertDescription } from '@/components/ui/alert';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog';
import RiskFrameworkEditor from '@/components/admin/config/RiskFrameworkEditor';
import EntityResolutionEditor from '@/components/admin/config/EntityResolutionEditor';
import SourceCatalogEditor from '@/components/admin/config/SourceCatalogEditor';
import PromptsEditor from '@/components/admin/config/PromptsEditor';
import ConfigHistory from '@/components/admin/config/ConfigHistory';

interface ConfigData {
  risk_framework: Record<string, any> | null;
  entity_resolution: Record<string, any> | null;
  source_catalog: Record<string, any> | null;
  prompts: Record<string, any> | null;
}

const TABS = [
  { key: 'risk_framework', label: 'Risk Framework' },
  { key: 'entity_resolution', label: 'Entity Resolution' },
  { key: 'source_catalog', label: 'Source Catalog' },
  { key: 'prompts', label: 'Prompts' },
] as const;

type TabKey = (typeof TABS)[number]['key'];

export default function ConfigPage() {
  const { token } = useAuth();
  const [configs, setConfigs] = useState<ConfigData>({
    risk_framework: null,
    entity_resolution: null,
    source_catalog: null,
    prompts: null,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState<TabKey>('risk_framework');
  const [resetting, setResetting] = useState(false);
  const [historyKey, setHistoryKey] = useState(0);

  const loadConfigs = useCallback(async () => {
    if (!token) return;
    try {
      const [rf, er, sc, pr] = await Promise.all([
        configAPI.get(token, 'risk_framework'),
        configAPI.get(token, 'entity_resolution'),
        configAPI.get(token, 'source_catalog'),
        configAPI.get(token, 'prompts'),
      ]);
      setConfigs({
        risk_framework: rf.data,
        entity_resolution: er.data,
        source_catalog: sc.data,
        prompts: pr.data,
      });
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadConfigs();
  }, [loadConfigs]);

  function handleUpdate(key: TabKey) {
    return (newData: Record<string, any>) => {
      setConfigs((prev) => ({ ...prev, [key]: newData }));
      setHistoryKey((k) => k + 1);
    };
  }

  async function handleReset() {
    if (!token) return;
    setResetting(true);
    setError('');
    try {
      const result = await configAPI.reset(token, activeTab);
      setConfigs((prev) => ({ ...prev, [activeTab]: result.data }));
      setHistoryKey((k) => k + 1);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setResetting(false);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <div className="w-8 h-8 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Pipeline Configuration</h1>
          <p className="text-sm text-slate-500 mt-1">
            Tune risk framework weights, scoring thresholds, source trust, and agent prompts.
          </p>
        </div>
        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button variant="outline" size="sm" disabled={resetting}>
              {resetting ? 'Resetting...' : 'Reset to Defaults'}
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent className="bg-white">
            <AlertDialogHeader>
              <AlertDialogTitle>Reset Configuration</AlertDialogTitle>
              <AlertDialogDescription>
                This will restore the <strong>{activeTab.replace(/_/g, ' ')}</strong> configuration
                to SRMF library defaults. All admin customizations for this section will be lost.
                This action is logged in the audit history.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Cancel</AlertDialogCancel>
              <AlertDialogAction onClick={handleReset}>
                Reset
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <Tabs
        value={activeTab}
        onValueChange={(v) => setActiveTab(v as TabKey)}
      >
        <TabsList className="bg-slate-100">
          {TABS.map((tab) => (
            <TabsTrigger key={tab.key} value={tab.key} className="text-sm">
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>

        <div className="mt-4 grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-6">
          <div>
            <TabsContent value="risk_framework" className="mt-0">
              {configs.risk_framework && token && (
                <RiskFrameworkEditor
                  key={`rf-${historyKey}`}
                  data={configs.risk_framework}
                  token={token}
                  onUpdate={handleUpdate('risk_framework')}
                />
              )}
            </TabsContent>
            <TabsContent value="entity_resolution" className="mt-0">
              {configs.entity_resolution && token && (
                <EntityResolutionEditor
                  key={`er-${historyKey}`}
                  data={configs.entity_resolution}
                  token={token}
                  onUpdate={handleUpdate('entity_resolution')}
                />
              )}
            </TabsContent>
            <TabsContent value="source_catalog" className="mt-0">
              {configs.source_catalog && token && (
                <SourceCatalogEditor
                  key={`sc-${historyKey}`}
                  data={configs.source_catalog}
                  token={token}
                  onUpdate={handleUpdate('source_catalog')}
                />
              )}
            </TabsContent>
            <TabsContent value="prompts" className="mt-0">
              {configs.prompts && token && (
                <PromptsEditor
                  key={`pr-${historyKey}`}
                  data={configs.prompts}
                  token={token}
                  onUpdate={handleUpdate('prompts')}
                />
              )}
            </TabsContent>
          </div>

          {/* Audit History sidebar */}
          <div className="hidden lg:block">
            {token && (
              <ConfigHistory
                key={`${activeTab}-${historyKey}`}
                configKey={activeTab}
                token={token}
              />
            )}
          </div>
        </div>
      </Tabs>
    </div>
  );
}
