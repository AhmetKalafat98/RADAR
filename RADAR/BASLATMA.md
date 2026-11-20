# İlan Radar — 7/24 Bulut Sunucusu (Render.com / Railway) Kurulum Rehberi

Bu uygulama bilgisayarınızın açık kalmasına gerek olmadan **7/24 bulut sunucusunda** çalışacak şekilde tasarlanmıştır. Cloudflare/bot korumasına takılmamak için tek veri kaynağı olarak **Gmail IMAP E-posta Köprüsü** (`imaplib`), tek sunucu olarak **FastAPI + derlenmiş React (`dist/`)** kullanılır.

---

## 1. İlan Sitelerinde "Yeni İlan E-posta Bildirimi" Açın

Takip etmek istediğiniz kriterleri ilgili sitelerde bir kez aratıp **"Aramayı Kaydet → E-posta ile Bildir"** seçeneğini açın:
- **Sahibinden.com:** Arama sonuç sayfasında *"Aramayı Kaydet"* → Bildirim tercihi **E-posta**.
- **Hepsiemlak / Emlakjet / Arabam.com:** Filtrelenmiş aramayı favoriye ekleyip *"Yeni ilan gelince e-posta gönder"* ayarını etkinleştirin.

Tüm bildirimlerin aynı Gmail adresine düşmesi yeterlidir.

---

## 2. Gmail Uygulama Şifresi Oluşturun

1. Google Hesabınızda **2 Adımlı Doğrulama**'yı açın.
2. **Güvenlik → Uygulama Şifreleri** sayfasından `"İlan Radar"` adıyla 16 haneli bir şifre üretin.
3. Bu 16 haneli şifreyi `IMAP_APP_PASSWORD` ortam değişkeni olarak saklayın (normal Gmail şifrenizi kullanmayın).

---

## 3. Render.com'a Tek Tıkla Dağıtım (`render.yaml`)

1. Bu projeyi GitHub reponuza yükleyin.
2. Render.com panelinde **New → Blueprint** seçeneğini tıklayın ve reponuzu seçin.
3. Render, proje kökündeki `render.yaml` ve `Dockerfile` dosyalarını otomatik algılar, `/var/data` kalıcı diskini bağlar ve tek konteynerde hem React arayüzünü hem FastAPI + APScheduler saatlik zamanlayıcıyı başlatır.
4. Kurulum ekranında aşağıdaki gizli ortam değişkenlerini (**Environment Variables**) girin:
   - `GEMINI_API_KEY`: Google AI Studio Gemini API anahtarınız (`gemini-2.5-flash`)
   - `IMAP_EMAIL`: Bildirimlerin geldiği Gmail adresiniz
   - `IMAP_APP_PASSWORD`: 16 haneli Gmail Uygulama Şifresi
   - `TELEGRAM_BOT_TOKEN`: `@BotFather` bot token'ınız
   - `TELEGRAM_CHAT_ID`: Fırsat bildirimlerini alacağınız Telegram sohbet ID'niz

> **Not (Ücretsiz Render Planı):** Ücretsiz Web Service planında kalıcı disk (Persistent Disk) yoksa geçici dosya sistemi yeniden başlatmada sıfırlanır; 7/24 kesintisiz kalıcılık için `render.yaml` içindeki `/var/data` diskini kullanabilir veya `DATABASE_URL` / `DB_PATH` değişkenini kalıcı bir volume yoluna bağlayabilirsiniz.

---

## 4. Railway Üzerinde Dağıtım

1. Railway panelinde **New Project → Deploy from GitHub Repo** seçin (proje kökündeki `Dockerfile` otomatik kullanılır).
2. Servise bir **Volume** ekleyin ve mount yolunu `/var/data` yapın.
3. **Variables** sekmesine `DATABASE_URL=sqlite:////var/data/ilan_takip.db`, `DB_PATH=/var/data/ilan_takip.db`, `GEMINI_API_KEY`, `IMAP_EMAIL`, `IMAP_APP_PASSWORD`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` ve `TZ=Europe/Istanbul` değişkenlerini ekleyin.
4. Sağlık kontrolü (Healthcheck) yolu olarak `/healthz` tanımlayın.

---

## 5. Yerel Tek Sunucu Testi (Opsiyonel)

Bilgisayarınızda da aynı tek-sunucu mimarisini (FastAPI + `dist/`) doğrulayabilirsiniz:

```bash
cp backend/.env.example backend/.env
npm install && npm run build
python3 -m venv backend/.venv && source backend/.venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Ardından tarayıcıda `http://127.0.0.1:8000` adresini açarak kontrol panelini kullanabilirsiniz.
