# Kişi Ara

**Kullanıcı adı, isim, telefon ve e-posta ile açık kaynak istihbarat (OSINT) toplayan masaüstü aracı.**
400+ platformda (GitHub, Instagram, Twitter/X, Reddit, Steam, Ekşi Sözlük,
DonanımHaber ve daha fazlası) kullanıcı adı arar, sonuçları **güven skoruyla**
sıralar ve rapor üretir.

Windows üzerinde Python + CustomTkinter ile çalışır. WhatsMyName kural setini
kullanır. Türkçe karakter katlaması (ı→i, ş→s, ğ→g, ç→c, ö→o, ü→u) ile
isimden kullanıcı adı varyantı üretir — bu, Türkçe isimlerde standart
araçların kaçırdığı hesapları bulur.

- **46 maddelik öz-test** — güvenlik, doğruluk, hız, önbellek
- **Gürültü filtresi** — aynı isimli farklı kişileri ayıklar, skoru 35 ile sınırlar
- **SSRF koruması** — özel ağ ve userinfo hilesi reddedilir
- **Tamamen yerel** — hiçbir veri kendi sunucumuza gitmez, hesap/abonelik yok

Tamamen yerel çalışır: hiçbir veri üçüncü taraf bir sunucuya gönderilmez,
yalnızca sorgulanan platformların kendi genel sayfalarına istek atılır.

## Özellikler

- **Kullanıcı adı taraması** — 400+ platform (WhatsMyName kural seti tabanlı)
- **İsim taraması** — Türkçe karakter katlama, varyant üretimi (bitişik, alt çizgili)
- **Telefon** — numara çözümleme, operatör/bölge tespiti, biçimlendirme
- **E-posta** — sızıntı ve hesap eşleştirme
- **Profil fotoğrafı** — onizleme ve önbelleğe alma
- **Gürültü filtresi** — aynı isimli farklı kişileri ayıklar, skoru 35 ile sınırlar
- **Güvenlik katmanı** — kontrol karakteri temizliği, URL doğrulama, SSRF koruması
- **Rapor çıktısı** — TXT/JSON, güven skoru ve kaynak etiketleriyle

## Dosyalar

| Dosya | İş |
|---|---|
| `kisiara.py` | Ana arayüz (CustomTkinter), sonuç tablosu, rapor |
| `isimtara.py` | İsimden kullanıcı adı varyantı üretimi ve tarama |
| `osint.py` | Alan adı / e-posta / genel OSINT toplama |
| `foto.py` | Profil fotoğrafı çekme, önbellek |
| `numara.py` | Telefon numarası çözümleme ve arama |
| `sitekurallari.py` | Platform kural tablosu |
| `sitekontrol.py` | Toplu site erişilebilirlik kontrolü |
| `gurultu.py` | Aynı isimli kişileri ayıklayan skorlama |
| `guvenlik.py` | Girdi temizliği, URL doğrulama |
| `dogrula.py` | Kural seti doğrulama |
| `igcek.py` | Instagram profil meta çekme |
| `denetim.py` | 46 maddelik öz-test paketi |

## Kurulum

```bash
git clone https://github.com/miltech0/kisi-arastirma.git
cd kisi-arastirma
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python denetim.py      # 46 test geçmeli
python kisiara.py      # arayüz
```

## Kullanım

```bash
python kisiara.py
```

veya `KisiAra.bat` (Windows). Öz-testler:

```bash
python denetim.py
```

## Veri kaynağı

Platform kural seti [WhatsMyName](https://github.com/WebBreacher/WhatsMyName)
projesinin açık verisine dayanır (`wmn-data.json`).

## Sınırlar

- Yalnızca herkese açık bilgileri toplar; giriş gerektiren platformlarda
  sonuç vermez.
- Platformlar istek hızını sınırlayabilir; arama yavaşlayabilir.
- Sonuçlar kesin kimlik tespiti değildir, aday listesidir.


## Yasal uyarı — ÖNEMLİ

Bu araç **yalnızca herkese açık** bilgileri toplar ve yalnızca:

- kendiniz hakkında,
- açıkça izin verdiğiniz kişi hakkında,
- kurumsal güvenlik testi / yetkili OSINT çalışması kapsamında

kullanılmalıdır.

**Başka bir kişiyi izinsiz takip etmek, taciz etmek, şantaj yapmak veya
kişisel verilerini toplamak Türkiye'de suçtur:**

- **TCK 123** — Kişilerin huzur ve sükununu bozma
- **TCK 134** — Özel hayatın gizliliğini ihlal (1-3 yıl hapis)
- **TCK 135** — Kişisel verileri hukuka aykırı olarak kaydetme (1-3 yıl)
- **TCK 136** — Verileri hukuka aykırı olarak verme/yayma (2-4 yıl)
- **KVKK 6698** — Kişisel Verilerin Korunması Kanunu

Topladığınız sonuçları paylaşmak, yayınlamak veya üçüncü kişiye vermek de
suç kapsamına girebilir. Sorumluluk tamamen kullanıcıya aittir; yazar
kabul etmez.

Bu yazılım hiçbir platformla bağlantılı değildir. Platform adları yalnızca
hangi sitelerin desteklendiğini belirtmek için kullanılmıştır (nominatif
kullanım).

## Katkı

Çatal açıp geliştirmek serbesttir.

```bash
python denetim.py      # 46 test — yeşil olmalı
```

Katkı kuralları:
- `denetim.py` yeşil olmalı; test kırılırsa kabul edilmez
- Gerçek kişi verisi (telefon, e-posta, gerçek hesap) içeren test veya örnek
  commit'lenmez — yalnızca `ornek-site.com`, `0532 123 45 67` gibi sahte veri
- Yeni platform eklerken `wmn-data.json` formatına uyulur
- Kimlik doğrulama atlatma, rate-limit aşma veya giriş gerektiren sayfa
  kazıma **kabul edilmez**

## Lisans

MIT — bkz. [LICENSE](LICENSE).
