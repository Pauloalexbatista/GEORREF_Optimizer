"use client";

import React, { useState } from "react";

export interface GuidedImportSummary {
  type: "alimentar" | "mobiliario";
  status: "success" | "error";
  message: string;
  num_warehouses?: number;
  num_vehicles?: number;
  num_deliveries?: number;
  num_routes?: number;
}

interface ImportWizardCardsProps {
  loading: boolean;
  toolLoadingType: "mobiliario" | "alimentar" | null;
  toolResultMsg: string | null;
  importSummary: GuidedImportSummary | null;
  onExcelUpload: (e: React.ChangeEvent<HTMLInputElement>) => void;
  onDownloadTemplate: () => void;
  onGuidedUpload: (type: "alimentar" | "mobiliario", files: File[]) => Promise<void>;
  onGeoreferenceTool: (e: React.ChangeEvent<HTMLInputElement>, toolType: "mobiliario" | "alimentar") => void;
}

type SlotKey = "stores" | "fleet" | "services";

interface SlotState {
  stores: File | null;
  fleet: File | null;
  services: File | null;
}

function FileSlot({
  label,
  hint,
  file,
  disabled,
  accentClass,
  onSelect,
  onClear,
}: {
  label: string;
  hint: string;
  file: File | null;
  disabled: boolean;
  accentClass: string;
  onSelect: (f: File) => void;
  onClear: () => void;
}) {
  return (
    <div
      className={`rounded-xl border px-3 py-2 text-left transition-all ${
        file
          ? "border-emerald-500/40 bg-emerald-500/10"
          : "border-zinc-800 bg-zinc-950/60 hover:border-zinc-700"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <span className="text-xs">{file ? "✅" : "⏳"}</span>
            <span className="text-xs font-semibold text-zinc-100 truncate">{label}</span>
          </div>
          <p className="text-[10px] text-zinc-400 truncate mt-0.5">
            {file ? file.name : hint}
          </p>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {file && (
            <button
              type="button"
              onClick={onClear}
              disabled={disabled}
              title="Remover ficheiro"
              className="text-[10px] px-1.5 py-1 rounded-md bg-zinc-800 hover:bg-rose-500/20 text-zinc-300 hover:text-rose-300 transition-colors cursor-pointer"
            >
              ✕
            </button>
          )}
          <label
            className={`cursor-pointer text-[11px] font-semibold px-2.5 py-1 rounded-lg border transition-colors ${accentClass}`}
          >
            <span>{file ? "Trocar" : "Escolher"}</span>
            <input
              type="file"
              accept=".txt,.csv,.tsv"
              disabled={disabled}
              className="hidden"
              onChange={(e) => {
                const chosen = e.target.files?.[0];
                if (chosen) onSelect(chosen);
                e.target.value = "";
              }}
            />
          </label>
        </div>
      </div>
    </div>
  );
}

export default function ImportWizardCards({
  loading,
  toolLoadingType,
  toolResultMsg,
  importSummary,
  onExcelUpload,
  onDownloadTemplate,
  onGuidedUpload,
  onGeoreferenceTool,
}: ImportWizardCardsProps) {
  const [alimentarFiles, setAlimentarFiles] = useState<SlotState>({
    stores: null,
    fleet: null,
    services: null,
  });
  const [mobiliarioFiles, setMobiliarioFiles] = useState<SlotState>({
    stores: null,
    fleet: null,
    services: null,
  });

  const updateSlot = (
    setter: React.Dispatch<React.SetStateAction<SlotState>>,
    key: SlotKey,
    file: File | null
  ) => {
    setter((prev) => ({ ...prev, [key]: file }));
  };

  const countSelected = (s: SlotState) =>
    [s.stores, s.fleet, s.services].filter(Boolean).length;

  const submitGuided = async (type: "alimentar" | "mobiliario", state: SlotState) => {
    const files = [state.stores, state.fleet, state.services].filter(
      (f): f is File => f !== null
    );
    if (files.length === 0) return;
    await onGuidedUpload(type, files);
  };

  const alimCount = countSelected(alimentarFiles);
  const mobCount = countSelected(mobiliarioFiles);

  return (
    <div className="max-w-6xl mx-auto mt-6 space-y-5">
      {/* 3 Opções Principais de Importação */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Opção 1: Ficheiro Excel Modelo (9 Abas) */}
        <div className="border border-zinc-800 rounded-2xl p-6 bg-zinc-900/40 hover:bg-zinc-900/60 transition-all flex flex-col justify-between space-y-4 shadow-lg border-t-2 border-t-indigo-500/60">
          <div className="text-center space-y-2">
            <div className="w-12 h-12 mx-auto rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
              <span className="text-2xl">📊</span>
            </div>
            <h3 className="text-sm font-bold text-white tracking-tight">
              1. Ficheiro Excel Modelo
            </h3>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Ficheiro Excel único de 9 abas com toda a informação necessária: Viaturas, Armazéns, Serviços e Regras.
            </p>
          </div>

          <div className="pt-2 flex flex-col items-center gap-2.5">
            <label className="cursor-pointer w-full text-center bg-gradient-to-r from-indigo-500 to-violet-500 hover:from-indigo-600 hover:to-violet-600 text-white rounded-xl px-4 py-2.5 text-xs font-semibold shadow-md shadow-indigo-500/10 transition-all block">
              <span>{loading ? "A carregar..." : "+ Selecionar Excel (.xlsx)"}</span>
              <input
                type="file"
                accept=".xlsx,.xls,.csv"
                onChange={onExcelUpload}
                disabled={loading}
                className="hidden"
              />
            </label>

            <button
              type="button"
              onClick={onDownloadTemplate}
              className="w-full py-2 px-3 rounded-xl border border-zinc-700/80 bg-zinc-950/60 hover:bg-zinc-800 text-xs font-medium text-zinc-200 hover:text-indigo-300 transition-colors flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <span>📥</span>
              <span>Exportar Modelo Excel (9 Abas)</span>
            </button>
          </div>
        </div>

        {/* Opção 2: Ficheiro Alimentar */}
        <div className="border border-zinc-800 rounded-2xl p-6 bg-zinc-900/40 hover:bg-zinc-900/60 transition-all flex flex-col justify-between space-y-4 shadow-lg border-t-2 border-t-amber-500/60">
          <div className="text-center space-y-1.5">
            <div className="w-12 h-12 mx-auto rounded-xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-400">
              <span className="text-2xl">🛒</span>
            </div>
            <div className="flex items-center justify-center gap-2">
              <h3 className="text-sm font-bold text-white tracking-tight">
                2. Ficheiro Alimentar
              </h3>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 font-semibold">
                {alimCount}/3
              </span>
            </div>
            <p className="text-xs text-zinc-400">
              Carregue os 3 ficheiros passo a passo (Armazéns/Lojas, Frota e Serviços).
            </p>
          </div>

          <div className="space-y-2">
            <FileSlot
              label="1. Armazéns / Lojas"
              hint="Ficheiro de lojas / armazéns (.txt)"
              file={alimentarFiles.stores}
              disabled={loading}
              accentClass="border-amber-500/40 bg-amber-500/10 text-amber-200 hover:bg-amber-500/20"
              onSelect={(f) => updateSlot(setAlimentarFiles, "stores", f)}
              onClear={() => updateSlot(setAlimentarFiles, "stores", null)}
            />
            <FileSlot
              label="2. Frota"
              hint="Ficheiro de viaturas / frota (.txt)"
              file={alimentarFiles.fleet}
              disabled={loading}
              accentClass="border-amber-500/40 bg-amber-500/10 text-amber-200 hover:bg-amber-500/20"
              onSelect={(f) => updateSlot(setAlimentarFiles, "fleet", f)}
              onClear={() => updateSlot(setAlimentarFiles, "fleet", null)}
            />
            <FileSlot
              label="3. Serviços / Pedidos"
              hint="Ficheiro de pedidos alimentares (.txt)"
              file={alimentarFiles.services}
              disabled={loading}
              accentClass="border-amber-500/40 bg-amber-500/10 text-amber-200 hover:bg-amber-500/20"
              onSelect={(f) => updateSlot(setAlimentarFiles, "services", f)}
              onClear={() => updateSlot(setAlimentarFiles, "services", null)}
            />
          </div>

          <button
            type="button"
            disabled={loading || alimCount === 0}
            onClick={() => submitGuided("alimentar", alimentarFiles)}
            className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-amber-600 to-orange-600 hover:from-amber-500 hover:to-orange-500 disabled:opacity-40 disabled:cursor-not-allowed text-white text-xs font-bold shadow-md transition-all cursor-pointer"
          >
            {loading
              ? "A importar Alimentar..."
              : alimCount === 3
              ? "Importar 3 Ficheiros Alimentar"
              : `Importar Alimentar (${alimCount}/3 selecionados)`}
          </button>
        </div>

        {/* Opção 3: Ficheiro de Mobiliário */}
        <div className="border border-zinc-800 rounded-2xl p-6 bg-zinc-900/40 hover:bg-zinc-900/60 transition-all flex flex-col justify-between space-y-4 shadow-lg border-t-2 border-t-emerald-500/60">
          <div className="text-center space-y-1.5">
            <div className="w-12 h-12 mx-auto rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
              <span className="text-2xl">📦</span>
            </div>
            <div className="flex items-center justify-center gap-2">
              <h3 className="text-sm font-bold text-white tracking-tight">
                3. Ficheiro de Mobiliário
              </h3>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 font-semibold">
                {mobCount}/3
              </span>
            </div>
            <p className="text-xs text-zinc-400">
              Carregue os 3 ficheiros do ERP de Mobiliário (Armazéns/Lojas, Frota e Serviços).
            </p>
          </div>

          <div className="space-y-2">
            <FileSlot
              label="1. Armazéns / Lojas (stores)"
              hint="Ficheiro stores.txt"
              file={mobiliarioFiles.stores}
              disabled={loading}
              accentClass="border-emerald-500/40 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/20"
              onSelect={(f) => updateSlot(setMobiliarioFiles, "stores", f)}
              onClear={() => updateSlot(setMobiliarioFiles, "stores", null)}
            />
            <FileSlot
              label="2. Frota (fleet)"
              hint="Ficheiro fleet.txt"
              file={mobiliarioFiles.fleet}
              disabled={loading}
              accentClass="border-emerald-500/40 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/20"
              onSelect={(f) => updateSlot(setMobiliarioFiles, "fleet", f)}
              onClear={() => updateSlot(setMobiliarioFiles, "fleet", null)}
            />
            <FileSlot
              label="3. Serviços (services)"
              hint="Ficheiro services.txt"
              file={mobiliarioFiles.services}
              disabled={loading}
              accentClass="border-emerald-500/40 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/20"
              onSelect={(f) => updateSlot(setMobiliarioFiles, "services", f)}
              onClear={() => updateSlot(setMobiliarioFiles, "services", null)}
            />
          </div>

          <button
            type="button"
            disabled={loading || mobCount === 0}
            onClick={() => submitGuided("mobiliario", mobiliarioFiles)}
            className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 disabled:opacity-40 disabled:cursor-not-allowed text-white text-xs font-bold shadow-md transition-all cursor-pointer"
          >
            {loading
              ? "A importar Mobiliário..."
              : mobCount === 3
              ? "Importar 3 Ficheiros Mobiliário"
              : `Importar Mobiliário (${mobCount}/3 selecionados)`}
          </button>
        </div>
      </div>

      {/* Painel de Acompanhamento da Importação */}
      {importSummary && (
        <div
          className={`rounded-2xl border p-4 text-xs ${
            importSummary.status === "success"
              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
              : "border-rose-500/40 bg-rose-500/10 text-rose-200"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold">
              {importSummary.status === "success" ? "✅" : "❌"} Acompanhamento da Importação (
              {importSummary.type === "alimentar" ? "Alimentar" : "Mobiliário"})
            </span>
            {importSummary.status === "success" && (
              <div className="flex flex-wrap gap-2 text-[11px]">
                <span className="px-2 py-0.5 rounded-md bg-zinc-900/70 border border-zinc-700">
                  Armazéns/Lojas: <strong>{importSummary.num_warehouses ?? 0}</strong>
                </span>
                <span className="px-2 py-0.5 rounded-md bg-zinc-900/70 border border-zinc-700">
                  Viaturas: <strong>{importSummary.num_vehicles ?? 0}</strong>
                </span>
                <span className="px-2 py-0.5 rounded-md bg-zinc-900/70 border border-zinc-700">
                  Serviços/Entregas: <strong>{importSummary.num_deliveries ?? 0}</strong>
                </span>
              </div>
            )}
          </div>
          <p className="mt-1.5 opacity-90">{importSummary.message}</p>
        </div>
      )}

      {/* Utilitário Secundário: Georreferenciação Rápida 1-Clique de .txt */}
      <div className="border border-zinc-800/80 rounded-2xl p-4 bg-zinc-950/40 flex flex-col md:flex-row items-center justify-between gap-4">
        <div className="text-center md:text-left">
          <div className="flex items-center justify-center md:justify-start gap-2">
            <span className="text-sm">⚡</span>
            <h4 className="text-xs font-bold text-zinc-200">
              Utilitário Rápido: Apenas adicionar coordenadas em ficheiro .txt
            </h4>
          </div>
          <p className="text-[11px] text-zinc-400 mt-0.5">
            Devolve o ficheiro .txt com coordenadas preenchidas sem alterar o projeto nem criar rotas.
          </p>
          {toolResultMsg && (
            <div className="mt-2 p-2 bg-emerald-500/10 border border-emerald-500/30 rounded-lg text-[11px] text-emerald-300 whitespace-pre-line">
              {toolResultMsg}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <label className="cursor-pointer bg-zinc-900 hover:bg-zinc-800 text-emerald-300 border border-emerald-500/30 rounded-xl px-3 py-2 text-xs font-semibold transition-all flex items-center gap-1.5">
            <span>📦</span>
            <span>{toolLoadingType === "mobiliario" ? "A georref..." : "Mobiliário (J/K & W/X)"}</span>
            <input
              type="file"
              accept=".txt,.csv,.tsv"
              onChange={(e) => onGeoreferenceTool(e, "mobiliario")}
              disabled={!!toolLoadingType || loading}
              className="hidden"
            />
          </label>

          <label className="cursor-pointer bg-zinc-900 hover:bg-zinc-800 text-amber-300 border border-amber-500/30 rounded-xl px-3 py-2 text-xs font-semibold transition-all flex items-center gap-1.5">
            <span>🛒</span>
            <span>{toolLoadingType === "alimentar" ? "A georref..." : "Alimentar (AA/AB)"}</span>
            <input
              type="file"
              accept=".txt,.csv,.tsv"
              onChange={(e) => onGeoreferenceTool(e, "alimentar")}
              disabled={!!toolLoadingType || loading}
              className="hidden"
            />
          </label>
        </div>
      </div>
    </div>
  );
}
