# Viral Video Studio — Web Panel

Şifreli, canlı aşama takipli, NVIDIA NIM AI destekli ve Cloudflare HTTPS tünelli referans video yükleme & özgün viral video üretim paneli.

## Erişim
- **Yerel Link:** `http://localhost:3456`
- **Cloudflare HTTPS Uzaktan Erişim:** `data/tunnel-url.txt` (Ayrıca panelde sağ üstteki **Ayarlar** penceresinde canlı görüntülenir ve tek tıkla kopyalanabilir.)
- **İlk Giriş Şifresi:** `data/initial-password.txt` (Giriş yaptıktan sonra **Ayarlar** penceresinden değiştirebilirsiniz.)

## Özellikler
- **Şifreli Giriş & HTTPS Koruması:** Scrypt hash + HMAC imzalı HttpOnly/Secure çerez + IP bazlı rate-limit koruması.
- **NVIDIA NIM Otomatik Viral Üretim:** Yüklenen referans videodan sahneleri çıkarır, Vision AI ile viral formülü analiz eder, özgün Türkçe senaryo yazar, FLUX görselleri + `edge-tts` Türkçe seslendirme + altyazı + `-14 LUFS` mastering ile hazır MP4 üretir.
- **Canlı Aşama Takibi (SSE):** Sayfa yenilemeden anlık aşama, yüzde ve işlem günlüğü.
- **İzleme & İndirme:** `206 Partial Content` destekli tarayıcı içi video oynatıcı ve tek tıkla indirme.
- **Sürekli Açık & Otomatik Başlatma:** `supervisor.mjs` hem web sunucusunu hem Cloudflare HTTPS tünelini otomatik izler ve yeniden başlatır; Windows yeniden başladığında sessizce otomatik açılır.

## Yönetim Komutları
- Arka planda başlat: `wscript.exe scripts\start-background.vbs`
- Durdur: `powershell -ExecutionPolicy Bypass -File scripts\stop-server.ps1`
- Otomatik başlatmayı yeniden kur: `powershell -ExecutionPolicy Bypass -File scripts\install-autostart.ps1`
- Şifre sıfırla: `node studio-cli.mjs reset-password "YeniSifre123!"`
- Sabit özel alan adı (opsiyonel): Cloudflare Zero Trust tünel token'ınızı `data/tunnel-token.txt` dosyasına kaydedip sunucuyu yeniden başlatabilirsiniz.
