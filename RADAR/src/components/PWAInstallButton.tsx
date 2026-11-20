import { useState } from 'react';
import { Download, PlusSquare, Share, Smartphone, X } from 'lucide-react';
import { usePWAInstall } from '../hooks/usePWAInstall';

interface PWAInstallButtonProps {
  /** Settings ekranında iOS kurulum rehberini her zaman gösterebilmek için */
  alwaysShowGuideFallback?: boolean;
  /** Üst barda kompakt görünüm */
  compact?: boolean;
}

export function PWAInstallButton({
  alwaysShowGuideFallback = false,
  compact = false,
}: PWAInstallButtonProps) {
  const { isInstallable, isInstalled, isIOS, install } = usePWAInstall();
  const [showIOSGuide, setShowIOSGuide] = useState(false);

  if (isInstalled) {
    return null;
  }

  const handlePrimaryClick = async () => {
    if (isInstallable) {
      await install();
      return;
    }
    setShowIOSGuide(true);
  };

  if (!isInstallable && !isIOS && !alwaysShowGuideFallback) {
    return null;
  }

  return (
    <>
      <button
        type="button"
        onClick={() => void handlePrimaryClick()}
        className={
          compact
            ? 'inline-flex items-center justify-center gap-1.5 min-h-[44px] px-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 active:scale-[0.98] transition whitespace-nowrap shrink-0'
            : 'inline-flex items-center justify-center gap-2 min-h-[44px] px-4 rounded-xl bg-slate-900 dark:bg-sky-600 hover:bg-slate-800 dark:hover:bg-sky-500 text-sm font-medium text-white active:scale-[0.98] transition whitespace-nowrap shrink-0'
        }
      >
        {isInstallable ? (
          <>
            <Download className="h-4 w-4" aria-hidden="true" />
            <span>{compact ? 'Yükle' : 'Uygulamayı Yükle'}</span>
          </>
        ) : (
          <>
            <Smartphone className="h-4 w-4" aria-hidden="true" />
            <span>{compact ? 'Ana Ekrana Ekle' : "iPhone'a Ana Ekrana Ekle"}</span>
          </>
        )}
      </button>

      {showIOSGuide && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="ios-pwa-guide-title"
          className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-950/60 backdrop-blur-xs p-0 sm:p-4"
          onClick={() => setShowIOSGuide(false)}
        >
          <div
            className="w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl bg-white dark:bg-slate-900 border-t sm:border border-slate-200 dark:border-slate-800 p-6 pb-[calc(1.5rem+env(safe-area-inset-bottom,0px))] sm:pb-6 space-y-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="w-10 h-1.5 rounded-full bg-slate-300 dark:bg-slate-700 mx-auto sm:hidden" />

            <div className="flex items-start justify-between gap-3">
              <div>
                <h3
                  id="ios-pwa-guide-title"
                  className="text-base font-semibold text-slate-900 dark:text-slate-50"
                >
                  iPhone&apos;da Tam Ekran Uygulama Kurulumu
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                  Safari adres çubuğu olmadan yerel iOS uygulaması gibi açmak için:
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowIOSGuide(false)}
                aria-label="Rehberi kapat"
                className="inline-flex h-11 w-11 items-center justify-center rounded-xl text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 shrink-0"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <ol className="space-y-3 text-sm text-slate-700 dark:text-slate-200">
              <li className="flex items-start gap-3 rounded-xl bg-slate-50 dark:bg-slate-950/70 p-3.5 border border-slate-200/70 dark:border-slate-800">
                <Share className="h-5 w-5 text-sky-600 dark:text-sky-400 shrink-0 mt-0.5" aria-hidden="true" />
                <span>
                  1. Safari alt çubuğundaki <strong>Paylaş</strong> simgesine dokunun.
                </span>
              </li>
              <li className="flex items-start gap-3 rounded-xl bg-slate-50 dark:bg-slate-950/70 p-3.5 border border-slate-200/70 dark:border-slate-800">
                <PlusSquare className="h-5 w-5 text-sky-600 dark:text-sky-400 shrink-0 mt-0.5" aria-hidden="true" />
                <span>
                  2. Aşağı kaydırıp <strong>Ana Ekrana Ekle</strong> seçeneğine dokunun ve{' '}
                  <strong>Ekle</strong>&apos;yi onaylayın.
                </span>
              </li>
            </ol>

            <button
              type="button"
              onClick={() => setShowIOSGuide(false)}
              className="w-full min-h-[48px] rounded-xl bg-slate-900 dark:bg-sky-600 hover:bg-slate-800 dark:hover:bg-sky-500 text-sm font-medium text-white active:scale-[0.99] transition"
            >
              Anladım
            </button>
          </div>
        </div>
      )}
    </>
  );
}
