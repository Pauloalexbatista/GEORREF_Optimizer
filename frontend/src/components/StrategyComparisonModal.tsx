"use client";

import React from "react";

export interface EfficiencyMetrics {
  vehicles_used: number;
  assigned_count: number;
  pending_count: number;
  total_km: number;
  total_duration_min: number;
  avg_utilization_pct: number;
  avg_load_pct?: number;
  avg_time_pct?: number;
  avg_stops_pct?: number;
  dominant_bottleneck?: string;
  underutilized_count: number;
  has_costs: boolean;
  total_cost_eur: number;
  cost_per_delivery_eur: number;
}

export interface ComparisonSide {
  routes: any[];
  efficiency_metrics: EfficiencyMetrics;
}

interface StrategyComparisonModalProps {
  isOpen: boolean;
  loading?: boolean;
  elapsedSec?: number;
  applying: boolean;
  clustersResult: ComparisonSide | null;
  minKmResult: ComparisonSide | null;
  onClose: () => void;
  onApply: (strategy: "clusters" | "min_km", side: ComparisonSide) => void;
}

function formatDurationHm(totalMin: number): string {
  const h = Math.floor(totalMin / 60);
  const m = Math.round(totalMin % 60);
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

export default function StrategyComparisonModal({
  isOpen,
  loading = false,
  elapsedSec = 0,
  applying,
  clustersResult,
  minKmResult,
  onClose,
  onApply,
}: StrategyComparisonModalProps) {
  if (!isOpen) return null;

  if (loading || !clustersResult || !minKmResult) {
    const mins = Math.floor(elapsedSec / 60);
    const secs = elapsedSec % 60;
    const timeStr = `${mins}m ${secs < 10 ? "0" : ""}${secs}s`;
    return (
      <div className="fixed inset-0 z-[120] bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
        <div className="bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 rounded-2xl w-full max-w-md shadow-2xl p-6 text-center space-y-4">
          <div className="w-12 h-12 mx-auto rounded-full border-4 border-indigo-200 dark:border-indigo-900 border-t-indigo-600 animate-spin" />
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-zinc-100">
              ⚖️ A Comparar Estratégias
            </h3>
            <p className="text-xs text-slate-600 dark:text-zinc-400 mt-1">
              A calcular <strong>Zonas Geográficas</strong> e <strong>Mínimos KM</strong> para apresentar o comparativo...
            </p>
          </div>
          <div className="font-mono text-xs font-bold text-indigo-700 dark:text-indigo-300 bg-indigo-50 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800/60 rounded-xl py-2 px-4 inline-block">
            Tempo decorrido: {timeStr}
          </div>
        </div>
      </div>
    );
  }

  const cM = clustersResult.efficiency_metrics;
  const kM = minKmResult.efficiency_metrics;
  const showCosts = Boolean(cM.has_costs || kM.has_costs);

  const rows: {
    label: string;
    clustersVal: string;
    minKmVal: string;
    clustersSub?: string;
    minKmSub?: string;
    winner: "clusters" | "min_km" | "tie";
  }[] = [
    {
      label: "Carros Usados",
      clustersVal: `${cM.vehicles_used}`,
      minKmVal: `${kM.vehicles_used}`,
      winner:
        cM.vehicles_used < kM.vehicles_used
          ? "clusters"
          : kM.vehicles_used < cM.vehicles_used
          ? "min_km"
          : "tie",
    },
    {
      label: "Entregas Atribuídas / Pendentes",
      clustersVal: `${cM.assigned_count} / ${cM.pending_count}`,
      minKmVal: `${kM.assigned_count} / ${kM.pending_count}`,
      winner:
        cM.assigned_count > kM.assigned_count
          ? "clusters"
          : kM.assigned_count > cM.assigned_count
          ? "min_km"
          : "tie",
    },
    {
      label: "KM Totais",
      clustersVal: `${cM.total_km.toFixed(1)} km`,
      minKmVal: `${kM.total_km.toFixed(1)} km`,
      winner:
        cM.total_km < kM.total_km
          ? "clusters"
          : kM.total_km < cM.total_km
          ? "min_km"
          : "tie",
    },
    {
      label: "Duração Total da Frota",
      clustersVal: formatDurationHm(cM.total_duration_min),
      minKmVal: formatDurationHm(kM.total_duration_min),
      winner:
        cM.total_duration_min < kM.total_duration_min
          ? "clusters"
          : kM.total_duration_min < cM.total_duration_min
          ? "min_km"
          : "tie",
    },
    {
      label: "Aproveitamento Médio (Fator Limitante)",
      clustersVal: `${cM.avg_utilization_pct.toFixed(1)}%${cM.dominant_bottleneck ? ` (${cM.dominant_bottleneck})` : ""}`,
      minKmVal: `${kM.avg_utilization_pct.toFixed(1)}%${kM.dominant_bottleneck ? ` (${kM.dominant_bottleneck})` : ""}`,
      clustersSub:
        cM.avg_load_pct !== undefined
          ? `Carga ${cM.avg_load_pct.toFixed(0)}% · Tempo ${cM.avg_time_pct?.toFixed(0)}% · Par. ${cM.avg_stops_pct?.toFixed(0)}%`
          : undefined,
      minKmSub:
        kM.avg_load_pct !== undefined
          ? `Carga ${kM.avg_load_pct.toFixed(0)}% · Tempo ${kM.avg_time_pct?.toFixed(0)}% · Par. ${kM.avg_stops_pct?.toFixed(0)}%`
          : undefined,
      winner:
        cM.avg_utilization_pct > kM.avg_utilization_pct
          ? "clusters"
          : kM.avg_utilization_pct > cM.avg_utilization_pct
          ? "min_km"
          : "tie",
    },
  ];

  if (showCosts) {
    rows.push({
      label: "Custo Estimado (Total / Entrega)",
      clustersVal: `${cM.total_cost_eur.toFixed(2)} € (${cM.cost_per_delivery_eur.toFixed(2)} €/ent.)`,
      minKmVal: `${kM.total_cost_eur.toFixed(2)} € (${kM.cost_per_delivery_eur.toFixed(2)} €/ent.)`,
      winner:
        cM.total_cost_eur < kM.total_cost_eur
          ? "clusters"
          : kM.total_cost_eur < cM.total_cost_eur
          ? "min_km"
          : "tie",
    });
  }

  return (
    <div className="fixed inset-0 z-[120] bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 rounded-2xl w-full max-w-2xl shadow-2xl overflow-hidden">
        <div className="px-6 py-4 bg-slate-100 dark:bg-zinc-950/60 border-b border-zinc-200 dark:border-zinc-800 flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-zinc-100">
              ⚖️ Comparação de Estratégias: Zonas vs. Mínimos KM
            </h2>
            <p className="text-xs text-slate-600 dark:text-zinc-400 mt-0.5">
              Escolha a solução mais eficiente para gravar nas rotas do projeto.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={applying}
            className="text-slate-500 hover:text-slate-800 dark:text-zinc-400 dark:hover:text-white text-lg cursor-pointer"
          >
            ✕
          </button>
        </div>

        <div className="p-6">
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="border-b border-zinc-200 dark:border-zinc-800 text-slate-600 dark:text-zinc-400 uppercase text-[10px]">
                <th className="py-2.5 text-left font-bold">Indicador</th>
                <th className="py-2.5 text-center font-bold text-indigo-700 dark:text-indigo-300">
                  Zonas Geográficas
                </th>
                <th className="py-2.5 text-center font-bold text-emerald-700 dark:text-emerald-300">
                  Mínimos KM
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
              {rows.map((r) => (
                <tr key={r.label}>
                  <td className="py-3 font-medium text-slate-700 dark:text-zinc-300">
                    {r.label}
                  </td>
                  <td
                    className={`py-3 text-center font-mono font-bold ${
                      r.winner === "clusters"
                        ? "text-emerald-700 dark:text-emerald-400"
                        : "text-slate-900 dark:text-zinc-100"
                    }`}
                  >
                    <div>{r.clustersVal} {r.winner === "clusters" && "★"}</div>
                    {r.clustersSub && (
                      <div className="text-[10px] font-sans font-normal text-slate-500 dark:text-zinc-400 mt-0.5">
                        {r.clustersSub}
                      </div>
                    )}
                  </td>
                  <td
                    className={`py-3 text-center font-mono font-bold ${
                      r.winner === "min_km"
                        ? "text-emerald-700 dark:text-emerald-400"
                        : "text-slate-900 dark:text-zinc-100"
                    }`}
                  >
                    <div>{r.minKmVal} {r.winner === "min_km" && "★"}</div>
                    {r.minKmSub && (
                      <div className="text-[10px] font-sans font-normal text-slate-500 dark:text-zinc-400 mt-0.5">
                        {r.minKmSub}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="px-6 py-4 bg-slate-50 dark:bg-zinc-950/60 border-t border-zinc-200 dark:border-zinc-800 flex flex-wrap items-center justify-between gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={applying}
            className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 dark:text-zinc-400 hover:bg-slate-200 dark:hover:bg-zinc-800 cursor-pointer"
          >
            Cancelar
          </button>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={applying}
              onClick={() => onApply("clusters", clustersResult)}
              className="px-4 py-2 rounded-xl text-xs font-bold bg-indigo-600 hover:bg-indigo-500 text-white shadow-md cursor-pointer disabled:opacity-50"
            >
              {applying ? "A gravar..." : "✅ Aplicar Zonas"}
            </button>
            <button
              type="button"
              disabled={applying}
              onClick={() => onApply("min_km", minKmResult)}
              className="px-4 py-2 rounded-xl text-xs font-bold bg-emerald-600 hover:bg-emerald-500 text-white shadow-md cursor-pointer disabled:opacity-50"
            >
              {applying ? "A gravar..." : "✅ Aplicar Mínimos KM"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
