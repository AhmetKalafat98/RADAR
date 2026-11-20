import { useMemo, useState } from 'react';
import { Check, Copy } from 'lucide-react';
import { parseRequirementsTxt } from '../utils/projectHelpers';

interface DependenciesViewProps {
  requirementsRaw: string;
  envExampleRaw: string;
}

type ViewMode = 'table' | 'raw' | 'env';

const PACKAGE_NOTES: Record<string, string> = {
  fastapi: 'REST API uç noktaları ve otomatik OpenAPI belgeleri.',
  'uvicorn[standard]': 'ASGI uygulama sunucusu.',
  pydantic: 'İstek/yanıt şema doğrulaması ve tip güvenliği.',
  'pydantic-settings': 'Ortam değişkenlerinin (.env) yapılandırılmış yüklenmesi.',
  'python-dotenv': '.env dosyasının çalışma zamanında okunması.',
  'python-multipart': 'Form verisi ve dosya yükleme desteği.',
  apscheduler: 'Saatlik tarama, analiz ve bildirim görev zamanlayıcısı.',
  playwright: 'connect_over_cdp("http://localhost:9222") tarayıcı bağlantısı.',
  beautifulsoup4: 'Yedek Gmail IMAP e-postalarından HTML ilan verisi ayrıştırma.',
  lxml: 'Hızlı HTML/XML ayrıştırıcı motoru.',
  'google-genai': 'Resmi Gemini SDK (gemini-2.5-flash, katı JSON yanıt desteği).',
  httpx: 'Telegram Bot API çağrıları için asenkron HTTP istemcisi.',
};

export function DependenciesView({ requirementsRaw, envExampleRaw }: DependenciesViewProps) {
  const [mode, setMode] = useState<ViewMode>('table');
  const [selectedCategory, setSelectedCategory] = useState<string>('Tümü');
  const [copied, setCopied] = useState(false);

  const packages = useMemo(() => parseRequirementsTxt(requirementsRaw), [requirementsRaw]);
  const categories = useMemo(
    () => ['Tümü', ...Array.from(new Set(packages.map((pkg) => pkg.category)))],
    [packages],
  );

  const filteredPackages =
    selectedCategory === 'Tümü'
      ? packages
      : packages.filter((pkg) => pkg.category === selectedCategory);

  const activeRawText = mode === 'env' ? envExampleRaw : requirementsRaw;
  const activeFileName = mode === 'env' ? 'backend/.env.example' : 'backend/requirements.txt';

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(activeRawText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="space-y-8">
      <section className="flex flex-col md:flex-row md:items-end md:justify-between gap-4">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>backend/requirements.txt</span>
            <span aria-hidden="true">·</span>
            <span className="font-mono tabular-nums">{packages.length} sabitlenmiş paket</span>
            <span aria-hidden="true">·</span>
            <span>sqlite3 ve imaplib Python standart kütüphanesinde yerleşiktir</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Python Bağımlılıkları ve Ortam Şablonu
          </h1>
          <p className="text-sm text-slate-600 max-w-2xl">
            Tüm paket sürümleri tekrarlanabilir kurulum için sabitlenmiştir. Eski <code className="font-mono text-slate-800">google-generativeai</code> yerine güncel <code className="font-mono text-slate-800">google-genai</code> SDK kullanılır.
          </p>
        </div>

        <div
          role="group"
          aria-label="Görünüm modu"
          className="inline-flex items-center gap-1 p-1 bg-slate-100 rounded-lg self-start"
        >
          {(
            [
              { id: 'table', label: 'Paket Listesi' },
              { id: 'raw', label: 'requirements.txt' },
              { id: 'env', label: '.env.example' },
            ] as const
          ).map((option) => (
            <button
              key={option.id}
              type="button"
              onClick={() => setMode(option.id)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                mode === option.id
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
      </section>

      {mode === 'table' ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            {categories.map((category) => (
              <button
                key={category}
                type="button"
                onClick={() => setSelectedCategory(category)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md border transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                  selectedCategory === category
                    ? 'border-slate-900 bg-slate-900 text-white'
                    : 'border-slate-200 bg-white text-slate-600 hover:text-slate-900 hover:border-slate-300'
                }`}
              >
                {category}
              </button>
            ))}
          </div>

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                    <th className="py-3 px-6">Paket</th>
                    <th className="py-3 px-4">Sürüm</th>
                    <th className="py-3 px-4">Katman</th>
                    <th className="py-3 px-6">Kullanım Amacı</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {filteredPackages.map((pkg) => (
                    <tr key={pkg.name} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3 px-6 font-mono font-semibold text-slate-900 whitespace-nowrap">
                        {pkg.name}
                      </td>
                      <td className="py-3 px-4 font-mono tabular-nums text-sky-700 whitespace-nowrap">
                        {pkg.version}
                      </td>
                      <td className="py-3 px-4 text-slate-600 whitespace-nowrap">{pkg.category}</td>
                      <td className="py-3 px-6 text-slate-600">
                        {PACKAGE_NOTES[pkg.name] ?? 'Backend çalışma zamanı bağımlılığı.'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : (
        <section className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-200 bg-slate-50">
            <span className="text-xs font-mono font-medium text-slate-700">{activeFileName}</span>
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
                  Kopyalandı
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  İçeriği Kopyala
                </>
              )}
            </button>
          </div>
          <pre className="p-5 overflow-x-auto text-xs font-mono leading-6 text-slate-800">
            <code>{activeRawText}</code>
          </pre>
        </section>
      )}
    </div>
  );
}
