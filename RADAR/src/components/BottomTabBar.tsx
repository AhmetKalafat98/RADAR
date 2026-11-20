import type { ComponentType } from 'react';
import { Radar, Settings, SlidersHorizontal } from 'lucide-react';
import type { WorkspaceTab } from './Sidebar';

interface BottomTabBarProps {
  activeTab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
  listingCount: number;
  criteriaCount: number;
}

const MOBILE_TABS: Array<{
  id: Exclude<WorkspaceTab, 'code'>;
  label: string;
  icon: ComponentType<{ className?: string }>;
}> = [
  { id: 'radar', label: 'Fırsatlar', icon: Radar },
  { id: 'criteria', label: 'Kriterler', icon: SlidersHorizontal },
  { id: 'settings', label: 'Ayarlar', icon: Settings },
];

export function BottomTabBar({
  activeTab,
  onSelectTab,
  listingCount,
  criteriaCount,
}: BottomTabBarProps) {
  const badges: Record<Exclude<WorkspaceTab, 'code'>, number | null> = {
    radar: listingCount > 0 ? listingCount : null,
    criteria: criteriaCount > 0 ? criteriaCount : null,
    settings: null,
  };

  return (
    <nav
      aria-label="Mobil alt gezinme"
      className="lg:hidden fixed bottom-0 inset-x-0 z-40 bg-white/90 dark:bg-slate-900/90 backdrop-blur-xl border-t border-slate-200/80 dark:border-slate-800/80 pb-safe"
    >
      <div className="grid grid-cols-3 max-w-lg mx-auto px-2">
        {MOBILE_TABS.map((tab) => {
          const Icon = tab.icon;
          // Kaynak Kod mobil görünümde Ayarlar altından açılır; aktif sekmeyi mantıksal eşle
          const isActive =
            activeTab === tab.id || (activeTab === 'code' && tab.id === 'settings');
          const badge = badges[tab.id];

          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onSelectTab(tab.id)}
              aria-current={isActive ? 'page' : undefined}
              className={`relative flex flex-col items-center justify-center min-h-[54px] py-1.5 rounded-xl transition-colors active:scale-95 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                isActive
                  ? 'text-sky-600 dark:text-sky-400'
                  : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
              }`}
            >
              <span className="relative inline-flex items-center justify-center">
                <Icon className="h-[22px] w-[22px]" aria-hidden="true" />
                {badge !== null && (
                  <span className="absolute -top-1.5 -right-3 min-w-[18px] h-[18px] px-1 rounded-full bg-sky-600 dark:bg-sky-500 text-white text-[10px] font-mono font-semibold tabular-nums flex items-center justify-center">
                    {badge > 99 ? '99+' : badge}
                  </span>
                )}
              </span>
              <span
                className={`text-[11px] mt-1 tracking-tight ${
                  isActive ? 'font-semibold' : 'font-medium'
                }`}
              >
                {tab.label}
              </span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}
