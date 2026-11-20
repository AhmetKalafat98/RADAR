import type {
  AramaKriteri,
  AyarDurumu,
  AyarGuncelleVerisi,
  IlanKaydi,
  KriterFormVerisi,
  SistemDurumu,
  TaramaRaporuOzeti,
} from '../types/api';

async function apiRequest<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      ...(options?.headers ?? {}),
    },
  });

  const text = await response.text();
  let parsed: Record<string, unknown> = {};
  if (text) {
    try {
      parsed = JSON.parse(text) as Record<string, unknown>;
    } catch {
      parsed = {};
    }
  }

  if (!response.ok) {
    const detail =
      typeof parsed.detail === 'string'
        ? parsed.detail
        : `Sunucu isteği başarısız oldu (HTTP ${response.status}).`;
    throw new Error(detail);
  }

  return parsed as T;
}

export function fetchDurum(): Promise<SistemDurumu> {
  return apiRequest<SistemDurumu>('/api/durum');
}

export async function fetchKriterler(): Promise<AramaKriteri[]> {
  const data = await apiRequest<{ kriterler: AramaKriteri[] }>('/api/kriterler');
  return data.kriterler ?? [];
}

export async function createKriter(payload: KriterFormVerisi): Promise<AramaKriteri> {
  const data = await apiRequest<{ kriter: AramaKriteri }>('/api/kriterler', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  return data.kriter;
}

export async function updateKriter(
  kriterId: number,
  payload: KriterFormVerisi,
): Promise<AramaKriteri> {
  const data = await apiRequest<{ kriter: AramaKriteri }>(`/api/kriterler/${kriterId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
  return data.kriter;
}

export async function toggleKriterDurum(
  kriterId: number,
  aktifMi: boolean,
): Promise<AramaKriteri> {
  const data = await apiRequest<{ kriter: AramaKriteri }>(`/api/kriterler/${kriterId}/durum`, {
    method: 'PATCH',
    body: JSON.stringify({ aktif_mi: aktifMi }),
  });
  return data.kriter;
}

export async function deleteKriter(kriterId: number): Promise<void> {
  await apiRequest<{ silinen_id: number }>(`/api/kriterler/${kriterId}`, {
    method: 'DELETE',
  });
}

export async function fetchIlanlar(): Promise<IlanKaydi[]> {
  const data = await apiRequest<{ ilanlar: IlanKaydi[] }>('/api/ilanlar?limit=200');
  return data.ilanlar ?? [];
}

export async function triggerManualScan(kriterId?: number): Promise<TaramaRaporuOzeti> {
  const data = await apiRequest<{ rapor: TaramaRaporuOzeti }>('/api/tara-simdi', {
    method: 'POST',
    body: JSON.stringify(kriterId ? { kriter_id: kriterId } : {}),
  });
  return data.rapor;
}

export function fetchAyarlar(): Promise<AyarDurumu> {
  return apiRequest<AyarDurumu>('/api/ayarlar');
}

export async function updateAyarlar(payload: AyarGuncelleVerisi): Promise<AyarDurumu> {
  const data = await apiRequest<{ ayarlar: AyarDurumu }>('/api/ayarlar', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
  return data.ayarlar;
}

export interface BaglantiTestSonucu {
  mesaj: string;
  basarili: boolean;
}

export async function testImapConnection(
  overrides?: Partial<Pick<AyarGuncelleVerisi, 'imap_host' | 'imap_port' | 'imap_folder' | 'imap_email'>>,
): Promise<BaglantiTestSonucu> {
  return apiRequest<BaglantiTestSonucu>('/api/ayarlar/imap-test', {
    method: 'POST',
    body: JSON.stringify(overrides ?? {}),
  });
}

export async function testGeminiConnection(): Promise<BaglantiTestSonucu> {
  return apiRequest<BaglantiTestSonucu>('/api/ayarlar/gemini-test', {
    method: 'POST',
  });
}

export async function testTelegramConnection(): Promise<BaglantiTestSonucu> {
  return apiRequest<BaglantiTestSonucu>('/api/ayarlar/telegram-test', {
    method: 'POST',
  });
}
