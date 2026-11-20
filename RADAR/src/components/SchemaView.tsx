import { useState } from 'react';
import { Check, Copy, Search } from 'lucide-react';
import { SCHEMA_TABLES, type SchemaTableSpec } from '../data/architectureSpec';

interface SchemaViewProps {
  schemaSql: string;
}

export function SchemaView({ schemaSql }: SchemaViewProps) {
  const [selectedTableId, setSelectedTableId] = useState<SchemaTableSpec['id']>('arama_kriterleri');
  const [columnQuery, setColumnQuery] = useState('');
  const [showDdl, setShowDdl] = useState(false);
  const [copiedSql, setCopiedSql] = useState(false);

  const selectedTable =
    SCHEMA_TABLES.find((table) => table.id === selectedTableId) ?? SCHEMA_TABLES[0];

  const normalizedQuery = columnQuery.trim().toLocaleLowerCase('tr-TR');
  const filteredColumns = selectedTable.columns.filter((col) => {
    if (!normalizedQuery) return true;
    return (
      col.name.toLocaleLowerCase('tr-TR').includes(normalizedQuery) ||
      col.sqlType.toLocaleLowerCase('tr-TR').includes(normalizedQuery) ||
      col.description.toLocaleLowerCase('tr-TR').includes(normalizedQuery)
    );
  });

  const handleCopySql = async () => {
    try {
      await navigator.clipboard.writeText(schemaSql);
      setCopiedSql(true);
      window.setTimeout(() => setCopiedSql(false), 2000);
    } catch {
      setCopiedSql(false);
    }
  };

  return (
    <div className="space-y-8">
      <section className="flex flex-col md:flex-row md:items-end md:justify-between gap-4">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>SQLite 3</span>
            <span aria-hidden="true">·</span>
            <span>PRAGMA foreign_keys = ON</span>
            <span aria-hidden="true">·</span>
            <span>PRAGMA journal_mode = WAL</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            SQLite Veritabanı Şeması
          </h1>
          <p className="text-sm text-slate-600 max-w-2xl">
            Üç temel tablo, benzersiz ilan anahtarı (<code className="font-mono text-slate-800">ilan_no UNIQUE</code>), yabancı anahtar bütünlüğü ve emsal sorgu indeksleri.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowDdl((prev) => !prev)}
          className="self-start md:self-auto px-4 py-2 text-xs font-medium rounded-lg border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600"
        >
          {showDdl ? 'Tablo Görünümüne Dön' : 'SQL DDL Kaynağını Göster'}
        </button>
      </section>

      {showDdl ? (
        <section className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-200 bg-slate-50">
            <span className="text-xs font-mono font-medium text-slate-700">
              backend/database.py · SCHEMA_SQL
            </span>
            <button
              type="button"
              onClick={handleCopySql}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0"
            >
              {copiedSql ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
                  Kopyalandı
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  SQL Kopyala
                </>
              )}
            </button>
          </div>
          <pre className="p-5 overflow-x-auto text-xs font-mono leading-6 text-slate-800 bg-white">
            <code>{schemaSql}</code>
          </pre>
        </section>
      ) : (
        <div className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div
              role="tablist"
              aria-label="Veritabanı tabloları"
              className="inline-flex items-center gap-1 p-1 bg-slate-100 rounded-lg overflow-x-auto max-w-full"
            >
              {SCHEMA_TABLES.map((table) => {
                const isSelected = table.id === selectedTable.id;
                return (
                  <button
                    key={table.id}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    onClick={() => {
                      setSelectedTableId(table.id);
                      setColumnQuery('');
                    }}
                    className={`px-3.5 py-2 text-xs font-mono font-medium rounded-md transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-sky-600 ${
                      isSelected
                        ? 'bg-white text-slate-900 shadow-xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {table.name} ({table.columns.length})
                  </button>
                );
              })}
            </div>

            <div className="relative w-full sm:w-64">
              <label htmlFor="column-search" className="sr-only">
                Sütunlarda ara
              </label>
              <Search
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="column-search"
                type="search"
                value={columnQuery}
                onChange={(event) => setColumnQuery(event.target.value)}
                placeholder="Sütun veya tip ara..."
                className="w-full pl-9 pr-3 py-2 text-xs bg-white border border-slate-300 rounded-lg text-slate-900 placeholder:text-slate-400 focus:border-sky-600 focus:outline-none"
              />
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-6 py-5 border-b border-slate-200 space-y-2">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="text-lg font-mono font-semibold text-slate-900">
                  {selectedTable.name}
                </h2>
                <span className="text-xs font-mono text-slate-500">
                  Anahtar: {selectedTable.primaryKey}
                </span>
              </div>
              <p className="text-sm text-slate-600">{selectedTable.summary}</p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                    <th className="py-3 px-6">Sütun Adı</th>
                    <th className="py-3 px-4">Tip</th>
                    <th className="py-3 px-4">Kısıtlamalar</th>
                    <th className="py-3 px-6">Açıklama</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {filteredColumns.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="py-8 px-6 text-center text-slate-500">
                        Arama ifadesiyle eşleşen sütun bulunamadı.
                      </td>
                    </tr>
                  ) : (
                    filteredColumns.map((column) => (
                      <tr key={column.name} className="hover:bg-slate-50/70 transition-colors">
                        <td className="py-3 px-6 font-mono font-semibold text-slate-900 whitespace-nowrap">
                          {column.name}
                        </td>
                        <td className="py-3 px-4 font-mono text-sky-700 whitespace-nowrap">
                          {column.sqlType}
                        </td>
                        <td className="py-3 px-4 font-mono text-slate-600 whitespace-nowrap">
                          {column.constraints}
                        </td>
                        <td className="py-3 px-6 text-slate-600 leading-relaxed">
                          {column.description}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 px-6 py-4 bg-slate-50 border-t border-slate-200 text-xs">
              <div className="space-y-1.5">
                <p className="font-semibold text-slate-900">İlişkiler (Foreign Keys)</p>
                <ul className="space-y-1 font-mono text-slate-600">
                  {selectedTable.relations.map((rel) => (
                    <li key={rel}>{rel}</li>
                  ))}
                </ul>
              </div>
              <div className="space-y-1.5">
                <p className="font-semibold text-slate-900">Performans İndeksleri</p>
                <ul className="space-y-1 font-mono text-slate-600">
                  {selectedTable.indexes.map((idx) => (
                    <li key={idx}>{idx}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
