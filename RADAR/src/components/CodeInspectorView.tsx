import { useMemo, useState } from 'react';
import { Check, Copy, Search } from 'lucide-react';
import {
  filterSourceLines,
  indexPythonSections,
  type BackendSourceKey,
} from '../utils/projectHelpers';

export interface BackendFileEntry {
  key: BackendSourceKey;
  path: string;
  subtitle: string;
  source: string;
}

interface CodeInspectorViewProps {
  files: BackendFileEntry[];
  activeFileKey: BackendSourceKey;
  onSelectFile: (key: BackendSourceKey) => void;
}

export function CodeInspectorView({
  files,
  activeFileKey,
  onSelectFile,
}: CodeInspectorViewProps) {
  const activeFile = files.find((f) => f.key === activeFileKey) ?? files[0];

  const normalizedSource = useMemo(
    () => activeFile.source.replace(/\r?\n$/, ''),
    [activeFile.source],
  );
  const sections = useMemo(
    () => indexPythonSections(normalizedSource, activeFile.key),
    [normalizedSource, activeFile.key],
  );

  const [selectedSectionId, setSelectedSectionId] = useState<string>('all');
  const [query, setQuery] = useState('');
  const [copied, setCopied] = useState(false);

  const activeSection = sections.find((s) => s.id === selectedSectionId);

  const visibleLines = useMemo(() => {
    if (activeSection) {
      return filterSourceLines(
        normalizedSource,
        query,
        activeSection.startLine,
        activeSection.endLine,
      );
    }
    return filterSourceLines(normalizedSource, query);
  }, [normalizedSource, query, activeSection]);

  const handleFileChange = (key: BackendSourceKey) => {
    onSelectFile(key);
    setSelectedSectionId('all');
    setQuery('');
    setCopied(false);
  };

  const handleCopySource = async () => {
    try {
      await navigator.clipboard.writeText(activeFile.source);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="space-y-6">
      <section className="flex flex-col md:flex-row md:items-end md:justify-between gap-4">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
            <span className="font-mono">{activeFile.path}</span>
            <span aria-hidden="true">·</span>
            <span className="font-mono tabular-nums">
              {normalizedSource.split(/\r?\n/).length} satır
            </span>
            <span aria-hidden="true">·</span>
            <span>{activeFile.subtitle}</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
            Kaynak Kod İnceleyici
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 max-w-2xl">
            Projedeki gerçek Python backend dosyaları ve başlatma rehberi doğrudan yansıtılır. Modül
            ve bölüm seçerek veya anahtar kelimeyle arama yaparak ilgili kod bloğuna ulaşabilirsiniz.
          </p>
        </div>

        <button
          type="button"
          onClick={handleCopySource}
          className="self-start md:self-auto inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-medium text-slate-800 dark:text-slate-100 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600"
        >
          {copied ? (
            <>
              <Check className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
              Kod Kopyalandı
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" aria-hidden="true" />
              Dosyayı Kopyala
            </>
          )}
        </button>
      </section>

      <div
        role="tablist"
        aria-label="Backend dosyaları"
        className="inline-flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800/80 rounded-lg overflow-x-auto max-w-full"
      >
        {files.map((file) => {
          const isSelected = file.key === activeFile.key;
          return (
            <button
              key={file.key}
              type="button"
              role="tab"
              aria-selected={isSelected}
              onClick={() => handleFileChange(file.key)}
              className={`px-3.5 py-2 text-xs font-mono font-medium rounded-md transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                isSelected
                  ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-50 shadow-xs'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
              }`}
            >
              {file.path}
            </button>
          );
        })}
      </div>

      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setSelectedSectionId('all')}
            className={`px-3 py-1.5 text-xs font-medium rounded-md border transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600 ${
              selectedSectionId === 'all'
                ? 'border-slate-900 dark:border-sky-600 bg-slate-900 dark:bg-sky-600 text-white'
                : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-slate-50'
            }`}
          >
            Tam Dosya
          </button>
          {sections.map((section) => (
            <button
              key={section.id}
              type="button"
              onClick={() => setSelectedSectionId(section.id)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md border transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                selectedSectionId === section.id
                  ? 'border-slate-900 dark:border-sky-600 bg-slate-900 dark:bg-sky-600 text-white'
                  : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-slate-50'
              }`}
            >
              {section.label}
            </button>
          ))}
        </div>

        <div className="relative w-full lg:w-64 shrink-0">
          <label htmlFor="code-search" className="sr-only">
            Kaynak kodda ara
          </label>
          <Search
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400"
            aria-hidden="true"
          />
          <input
            id="code-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Fonksiyon veya sütun ara..."
            className="w-full pl-9 pr-3 py-2 text-xs bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:border-sky-600 focus:outline-none"
          />
        </div>
      </div>

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-3 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 text-xs text-slate-600 dark:text-slate-400">
          <span className="font-mono">
            {activeSection
              ? `${activeFile.path} · ${activeSection.label} (Satır ${activeSection.startLine}–${activeSection.endLine})`
              : `${activeFile.path} (Tamamı)`}
          </span>
          <span className="font-mono tabular-nums">{visibleLines.length} satır gösteriliyor</span>
        </div>

        <div className="overflow-x-auto max-h-[640px] overflow-y-auto">
          {visibleLines.length === 0 ? (
            <div className="py-12 px-6 text-center text-sm text-slate-500 dark:text-slate-400">
              Arama terimiyle eşleşen satır bulunamadı.
            </div>
          ) : (
            <table className="w-full border-collapse font-mono text-xs leading-6">
              <tbody>
                {visibleLines.map((line) => (
                  <tr
                    key={line.lineNumber}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/50"
                  >
                    <td className="select-none w-14 py-0.5 pl-4 pr-3 text-right text-slate-400 dark:text-slate-500 tabular-nums border-r border-slate-100 dark:border-slate-800 align-top">
                      {line.lineNumber}
                    </td>
                    <td className="py-0.5 px-4 text-slate-800 dark:text-slate-200 whitespace-pre">
                      {line.text}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
