import { useState } from 'react';
import { Check, Copy, FileText, Folder } from 'lucide-react';
import { PIPELINE_STEPS, PROJECT_TREE, type TreeNode } from '../data/architectureSpec';
import { buildSetupCommand } from '../utils/projectHelpers';

interface ArchitectureViewProps {
  onNavigateToFile: (path: string) => void;
}

type TreeFilter = 'all' | 'ready' | 'next';

export function ArchitectureView({ onNavigateToFile }: ArchitectureViewProps) {
  const [treeFilter, setTreeFilter] = useState<TreeFilter>('all');
  const [includeTests, setIncludeTests] = useState(true);
  const [copiedCommand, setCopiedCommand] = useState(false);

  const visibleNodes = PROJECT_TREE.filter((node) => {
    if (treeFilter === 'ready') return node.status === 'Hazır';
    if (treeFilter === 'next') return node.status === 'Sonraki Aşama';
    return true;
  });

  const setupCommand = buildSetupCommand(includeTests);

  const handleCopyCommand = async () => {
    try {
      await navigator.clipboard.writeText(setupCommand);
      setCopiedCommand(true);
      window.setTimeout(() => setCopiedCommand(false), 2000);
    } catch {
      setCopiedCommand(false);
    }
  };

  const isInspectableFile = (node: TreeNode) =>
    node.path === 'backend/database.py' ||
    node.path === 'backend/scraper.py' ||
    node.path === 'backend/scheduler.py' ||
    node.path === 'backend/analyzer.py' ||
    node.path === 'backend/notifier.py' ||
    node.path === 'backend/requirements.txt';

  return (
    <div className="space-y-10">
      <section className="space-y-3">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
          <span>SQLite WAL · Playwright CDP + IMAP</span>
          <span aria-hidden="true">·</span>
          <span>APScheduler Saatlik Tarama</span>
          <span aria-hidden="true">·</span>
          <span>Gemini 2.5 Flash (JSON) · Telegram Bot API</span>
        </div>
        <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 text-balance max-w-3xl">
          Emlak ve Araç İlan Takip Mimarisi
        </h1>
        <p className="text-sm sm:text-base text-slate-600 max-w-3xl leading-relaxed">
          Veritabanı, tarayıcı ve zamanlayıcı katmanlarına ek olarak son 20 emsalle <code className="font-mono text-slate-800">gemini-2.5-flash</code> katı JSON kıyaslaması yapan <code className="font-mono text-slate-800">backend/analyzer.py</code> ve fiyat limiti altındaki fırsatları bildiren <code className="font-mono text-slate-800">backend/notifier.py</code> modülleri tamamlandı.
        </p>
      </section>

      <section aria-labelledby="pipeline-heading" className="space-y-4">
        <div className="flex items-baseline justify-between border-b border-slate-200 pb-3">
          <h2 id="pipeline-heading" className="text-base font-semibold text-slate-900">
            Uçtan Uca Veri Akışı
          </h2>
          <span className="text-xs text-slate-500 font-mono tabular-nums">4 aşama</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
          {PIPELINE_STEPS.map((step) => (
            <div
              key={step.order}
              className="bg-white border border-slate-200 rounded-lg p-5 flex flex-col justify-between space-y-4"
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span className="font-mono font-semibold text-sky-700 tabular-nums">{step.order}</span>
                  <span className="font-mono truncate max-w-[180px]">{step.module}</span>
                </div>
                <h3 className="text-sm font-semibold text-slate-900">{step.title}</h3>
                <p className="text-xs text-slate-600 leading-relaxed">{step.detail}</p>
              </div>
              <p className="pt-3 border-t border-slate-100 text-xs font-mono text-slate-700">
                {step.mechanism}
              </p>
            </div>
          ))}
        </div>
      </section>

      <section aria-labelledby="tree-heading" className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-200 pb-3">
          <div>
            <h2 id="tree-heading" className="text-base font-semibold text-slate-900">
              Proje Klasör Yapısı
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              İncelemek istediğiniz hazır backend dosyasına tıklayarak doğrudan içeriğini açabilirsiniz.
            </p>
          </div>

          <div
            role="group"
            aria-label="Klasör durumu filtresi"
            className="inline-flex items-center gap-1 p-1 bg-slate-100 rounded-lg self-start"
          >
            {(
              [
                { id: 'all', label: 'Tümü' },
                { id: 'ready', label: 'Hazır Dosyalar' },
                { id: 'next', label: 'Sonraki Aşamalar' },
              ] as const
            ).map((option) => (
              <button
                key={option.id}
                type="button"
                onClick={() => setTreeFilter(option.id)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                  treeFilter === option.id
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                  <th className="py-3 px-4">Dosya / Klasör Yolu</th>
                  <th className="py-3 px-4">Sorumluluk</th>
                  <th className="py-3 px-4 text-right">Durum</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {visibleNodes.map((node) => {
                  const clickable = isInspectableFile(node);
                  return (
                    <tr key={node.path} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-2.5 px-4 font-mono text-xs whitespace-nowrap">
                        <div
                          className="flex items-center gap-2"
                          style={{ paddingLeft: `${node.depth * 18}px` }}
                        >
                          {node.kind === 'dir' ? (
                            <Folder className="h-4 w-4 text-sky-700 shrink-0" aria-hidden="true" />
                          ) : (
                            <FileText className="h-4 w-4 text-slate-400 shrink-0" aria-hidden="true" />
                          )}
                          {clickable ? (
                            <button
                              type="button"
                              onClick={() => onNavigateToFile(node.path)}
                              className="text-sky-700 font-medium hover:underline focus-visible:outline-2 focus-visible:outline-sky-600 rounded-xs"
                            >
                              {node.path}
                            </button>
                          ) : (
                            <span
                              className={
                                node.kind === 'dir'
                                  ? 'font-semibold text-slate-900'
                                  : 'text-slate-700'
                              }
                            >
                              {node.path}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-2.5 px-4 text-xs text-slate-600">{node.role}</td>
                      <td className="py-2.5 px-4 text-right whitespace-nowrap text-xs font-medium">
                        <span
                          className={
                            node.status === 'Hazır' ? 'text-emerald-700' : 'text-slate-500'
                          }
                        >
                          {node.status}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section aria-labelledby="setup-heading" className="bg-white border border-slate-200 rounded-lg p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 id="setup-heading" className="text-base font-semibold text-slate-900">
              Kurulum ve Doğrulama Komutu
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Sanal ortam oluşturur, bağımlılıkları kurar, tek seferlik tarama akışını dener ve tüm birim testlerini çalıştırır.
            </p>
          </div>
          <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer select-none whitespace-nowrap">
            <input
              type="checkbox"
              checked={includeTests}
              onChange={(event) => setIncludeTests(event.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-sky-600 focus:ring-sky-600"
            />
            Birim testlerini dahil et
          </label>
        </div>

        <div className="flex flex-col sm:flex-row sm:items-center gap-3 bg-slate-900 text-slate-100 rounded-md p-4">
          <code className="flex-1 text-xs font-mono leading-relaxed break-all">{setupCommand}</code>
          <button
            type="button"
            onClick={handleCopyCommand}
            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-md bg-slate-800 hover:bg-slate-700 text-xs font-medium text-white transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-400"
          >
            {copiedCommand ? (
              <>
                <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                Kopyalandı
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                Kopyala
              </>
            )}
          </button>
        </div>
      </section>
    </div>
  );
}
