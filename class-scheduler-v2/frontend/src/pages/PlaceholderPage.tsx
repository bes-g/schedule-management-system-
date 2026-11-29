import React from 'react';
import { ArrowLeft, Wrench } from 'lucide-react';

interface PlaceholderPageProps {
  title: string;
  description: string;
  phaseLabel: string;
  onBack: () => void;
}

export function PlaceholderPage({ title, description, phaseLabel, onBack }: PlaceholderPageProps) {
  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-8 shadow-card dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-400">
            <Wrench className="h-5 w-5" />
          </div>
          <div>
            <span className="inline-flex rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">
              {phaseLabel}
            </span>
            <h1 className="mt-1.5 text-xl font-bold tracking-tight text-slate-900 dark:text-white">{title}</h1>
            <p className="mt-1 max-w-xl text-sm text-slate-500 dark:text-slate-400">{description}</p>
          </div>
        </div>

        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Dashboard</span>
        </button>
      </div>
    </div>
  );
}
