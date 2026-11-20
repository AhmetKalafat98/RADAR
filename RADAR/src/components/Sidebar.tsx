import type { ComponentType } from 'react';
import { Code2, Radar, Settings, SlidersHorizontal } from 'lucide-react';

export type WorkspaceTab = 'radar' | 'criteria' | 'settings' | 'code';

interface SidebarProps {
  activeTab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
  listingCount: number;
  criteriaCount: number;
  moduleCount: number;
}

const NAV_ITEMS: Array<{
  id: WorkspaceTab;
  label: string;
  icon: ComponentType<{ className?: string }>;
}> = [
  { id: 'radar', label: 'Fırsatlar', icon: Radar },
  { id: 'criteria', label: 'Kriterler', icon: SlidersHorizontal },
  { id: 'settings', label: 'Ayarlar', icon: Settings },
  { id: 'code', label: 'Kaynak Kod', icon: Code2 },
];

export function Sidebar({
  activeTab,
  onSelectTab,
  listingCount,
  criteriaCount,
  moduleCount,
}: SidebarProps) {
  const counts: Record<WorkspaceTab, string> = {
    radar: `${listingCount}`,
    criteria: `${criteriaCount}`,
    settings: '.env',
    code: `${moduleCount} dosya`,
  };

  return (
    <aside className="hidden lg:block lg:sticky lg:top-0 lg:h-screen w-64 shrink-0">
      <div className="flex h-full flex-col justify-between bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800">
        <div>
          <div className="flex items-center h-16 px-6 border-b border-slate-200 dark:border-slate-800">
            <span className="text-base font-bold tracking-tight text-slate-900 dark:text-slate-50 whitespace-nowrap">
              İlan Radar
            </span>
          </div>

          <nav aria-label="Ana gezinme" className="p-3 space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectTab(item.id)}
                  aria-current={isActive ? 'page' : undefined}
                  className={`w-full min-h-[44px] flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors text-left focus-visible:outline-2 focus-visible:outline-sky-600 ${
                    isActive
                      ? 'bg-slate-900 dark:bg-sky-600 text-white'
                      : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-50'
                  }`}
                >
                  <span className="flex items-center gap-2.5 min-w-0">
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        isActive
                          ? 'text-sky-300 dark:text-sky-100'
                          : 'text-slate-400 dark:text-slate-500'
                      }`}
                    />
                    <span className="truncate">{item.label}</span>
                  </span>
                  <span
                    className={`text-xs font-mono tabular-nums shrink-0 ${
                      isActive
                        ? 'text-slate-300 dark:text-sky-100'
                        : 'text-slate-400 dark:text-slate-500'
                    }`}
                  >
                    {counts[item.id]}
                  </span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="p-5 border-t border-slate-200 dark:border-slate-800 space-y-1.5">
          <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
            7/24 Bulut · FastAPI + IMAP
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
            PC bağlantısı olmadan Gmail IMAP köprüsü, Gemini 2.5 Flash emsal kıyaslaması ve
            Telegram fırsat bildirimleri tek sunucuda.
          </p>
        </div>
      </div>
    </aside>
  );
}
