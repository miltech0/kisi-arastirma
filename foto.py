# -*- coding: utf-8 -*-
"""Profil fotoğrafı çekme — platform başına farklı yöntem.

Platform davranışları (2026-11, ölçüldü):
  github    → og:image, avatars.githubusercontent.com (güvenilir)
  eksisozluk→ og:image, img.ekstat.com (güvenilir)
  dribbble  → og:image, cdn.dribbble.com (güvenilir)
  steam     → og:image (ama 429 rate-limit olabilir)
  instagram → og:image YOK, JS kabuğu döner (düz HTTP ile fotoğraf alınamaz)
  facebook  → girişsiz og:image genelde kullanıcı fotoğrafı vermez
  linkedin  → 999 bot koruması
  x/tiktok  → login duvarı

Instagram/Facebook fotoğrafı için gerçek tarayıcı gerekir — bu modül dener,
alamazsa boş döner (sahte görsel üretmez).
"""
import hashlib
import os
import re

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fotolar")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36")
# Instagram/Facebook girişsiz tarayıcı UA'sına og:image VERMİYOR (JS kabuğu, 538KB,
# profile_picture:null). Ama mesajlaşma/sosyal bot UA'larına TAM sayfayı veriyor
# (ölçüldü: 919KB, og:image dolu — Googlebot/TelegramBot/WhatsApp aynı sonuç).
# Bu, link önizlemesi (unfurl) mekanizması. Foto çekmek için bu UA kullanılır.
UA_ONIZLEME = "TelegramBot (like TwitterBot)"
_OTURUM = None


def _oturum():
    global _OTURUM
    if _OTURUM is None:
        import requests
        _OTURUM = requests.Session()
        _OTURUM.headers.update({"User-Agent": UA,
                                "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"})
    return _OTURUM


def foto_url(url: str) -> str:
    """Profil sayfasından fotoğraf URL'si çıkar. Boşsa '' döner."""
    # Instagram/Facebook: normal UA JS kabuğu alır (og:image yok) → önizleme UA'sı dene
    ua_listesi = [UA]
    if any(x in url for x in ("instagram.com", "facebook.com")):
        ua_listesi = [UA_ONIZLEME, UA]
    for ua in ua_listesi:
        try:
            r = _oturum().get(url, timeout=15, allow_redirects=True,
                              headers={"User-Agent": ua})
        except Exception:
            continue
        if r.status_code != 200:
            continue
        t = r.text
        for desen in (r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)',
                      r'content=["\']([^"\']+)["\'][^>]*property=["\']og:image["\']',
                      r'name=["\']twitter:image["\'][^>]*content=["\']([^"\']+)',
                      r'content=["\']([^"\']+)["\'][^>]*name=["\']twitter:image["\']'):
            m = re.search(desen, t, re.I)
            if m:
                aday = m.group(1).replace("&amp;", "&")
                if aday.startswith("//"):
                    aday = "https:" + aday
                # platformun kendi varsayılan görselleri — fotoğraf sayılmaz
                if any(x in aday.lower() for x in ("default_avatar", "placeholder",
                                                    "responsiveness/header", "steam_logo",
                                                    "shared/images/")):
                    continue
                return aday
    return ""


def ig_hesap_var(url: str) -> bool | None:
    """Instagram'da hesap var mı? None = bilinmiyor.

    Ölçüm (önizleme UA'sı ile): hesap VARSA HTML ~880KB ve <title> gerçek adı
    içerir ("Ad (@kullanici) • Instagram profile"); hesap YOKSA ~537KB ve
    <title> sadece "Instagram" olur. Bu, girişsiz fotoğraf çekmenin yan ürünü.
    """
    try:
        r = _oturum().get(url, timeout=15, allow_redirects=True,
                          headers={"User-Agent": UA_ONIZLEME})
    except Exception:
        return None
    if r.status_code != 200:
        return None
    m = re.search(r"<title[^>]*>(.*?)</title>", r.text, re.S)
    if not m:
        return None
    baslik = m.group(1).strip()
    # "@" HTML-encode gelir (&#064;) — çözülmeden kontrol edilirse hep None döner
    baslik = (baslik.replace("&#064;", "@").replace("&amp;", "&")
              .replace("&#39;", "'").replace("&quot;", '"').replace("&lt;", "<")
              .replace("&gt;", ">"))
    if baslik == "Instagram":
        return False
    if "(@" in baslik and "Instagram" in baslik:
        return True
    return None


def indir(url_foto: str, boyut: tuple = (52, 52)) -> str:
    """Fotoğrafı indir, kare kırp, yuvarlak maske uygula. Yerel yol döner."""
    if not url_foto:
        return ""
    os.makedirs(CACHE, exist_ok=True)
    anahtar = hashlib.sha1((url_foto + str(boyut)).encode()).hexdigest()[:16]
    hedef = os.path.join(CACHE, anahtar + ".png")
    if os.path.exists(hedef):
        return hedef
    try:
        # guvenli_url: og:image etiketine saldırgan `file://` veya iç ağ adresi
        # koyabilir (SSRF). Sadece http/https + gerçek alan adı kabul edilir.
        from guvenlik import guvenli_url
        guvenli = guvenli_url(url_foto)
        if not guvenli:
            return ""
        # akış hâlinde indir — Content-Length yalan olsa da en fazla 8 MB alınır.
        # Sınırsız indirme + PIL decompression bomb = disk/RAM tükenmesi.
        EN_FAZLA = 8 * 1024 * 1024
        yigin = bytearray()
        with _oturum().get(guvenli, timeout=15, stream=True) as r:
            if r.status_code != 200:
                return ""
            for parca in r.iter_content(65536):
                yigin.extend(parca)
                if len(yigin) > EN_FAZLA:
                    return ""
        if len(yigin) < 500:
            return ""
        from io import BytesIO

        from PIL import Image, ImageDraw, ImageOps
        # Decompression bomb koruması: 40 MP üstü görsel reddedilir.
        Image.MAX_IMAGE_PIXELS = 40_000_000
        im = Image.open(BytesIO(bytes(yigin)))
        if im.width * im.height > 40_000_000:
            return ""
        im = im.convert("RGBA")
        im = ImageOps.fit(im, boyut, Image.LANCZOS)
        # yuvarlak maske
        maske = Image.new("L", boyut, 0)
        ImageDraw.Draw(maske).ellipse((0, 0, boyut[0] - 1, boyut[1] - 1), fill=255)
        im.putalpha(maske)
        im.save(hedef)
        return hedef
    except Exception:
        return ""


def getir(url_profil: str, boyut: tuple = (52, 52)) -> str:
    """Profil sayfası → yerel yuvarlak fotoğraf yolu (yoksa '').

    Sonuç PROFİL url'siyle de önbelleğe yazılır; böylece kart çizerken ağa
    çıkmadan `onbellekten()` ile bulunur.
    """
    hazir = onbellekten(url_profil, boyut)
    if hazir:
        return hazir
    u = foto_url(url_profil)
    if not u and IG_URL_DOSYASI_oku():
        kullanici = _kullanici_ayikla(url_profil)
        u = ig_foto_kullanici(kullanici)
    yol = indir(u, boyut)
    if yol:
        # foto URL'si anahtarıyla yazıldı → profil URL'si anahtarıyla kopyala
        hedef = os.path.join(CACHE, _anahtar(url_profil, boyut) + ".png")
        if not os.path.exists(hedef):
            try:
                import shutil
                shutil.copyfile(yol, hedef)
            except Exception:
                pass
    return yol


def _kullanici_ayikla(url: str) -> str:
    m = re.search(r"(?:instagram\.com|x\.com|twitter\.com|tiktok\.com/@)/"
                  r"([A-Za-z0-9._]+)", url)
    return m.group(1) if m else ""


def IG_URL_DOSYASI_oku() -> bool:
    return os.path.exists(IG_URL_DOSYASI)


# ------------------------------------------------------------ toplu / önbellek
def _anahtar(url: str, boyut) -> str:
    """Önbellek anahtarı — PROFİL url'siyle, foto URL'siyle DEĞİL.

    `getir()` önce foto URL'sini bulup `indir()` çağırır; `indir()` foto URL'siyle
    anahtarlar. Kart çizerken elimizde sadece profil URL'si var, foto URL'sini
    bilmiyoruz. Bu yüzden `getir()` sonucu AYRICA profil URL'siyle de yazılır.
    """
    return hashlib.sha1((url + str(boyut)).encode()).hexdigest()[:16]


def onbellekten(url_profil: str, boyut: tuple = (40, 40)) -> str:
    """Sadece diske bak — ağ isteği YOK. Kart çizerken kullanılır (hızlı)."""
    yol = os.path.join(CACHE, _anahtar(url_profil, boyut) + ".png")
    return yol if os.path.exists(yol) else ""


def onbellek_temizle(en_fazla_dosya: int = 2000, gun: int = 30) -> int:
    """Önbelleği sınırla: eski dosyaları sil, toplam sayıyı `en_fazla_dosya`ya indir.

    Sınırsız büyüyordu — her arama yeni profil fotoğrafı indiriyor.
    Silinen dosya sayısını döner.
    """
    if not os.path.isdir(CACHE):
        return 0
    import time as _t
    simdi = _t.time()
    dosyalar = []
    for ad in os.listdir(CACHE):
        if not ad.endswith(".png"):
            continue
        p = os.path.join(CACHE, ad)
        try:
            st = os.stat(p)
        except OSError:
            continue
        # 30 günden eski → sil
        if simdi - st.st_mtime > gun * 86400:
            try:
                os.remove(p)
                continue
            except OSError:
                continue
        dosyalar.append((st.st_mtime, p))
    # hâlâ fazlaysa en eskiden başlayarak sil
    silinen = 0
    if len(dosyalar) > en_fazla_dosya:
        dosyalar.sort()
        for _, p in dosyalar[:len(dosyalar) - en_fazla_dosya]:
            try:
                os.remove(p)
                silinen += 1
            except OSError:
                pass
    return silinen


def toplu_cek(profiller, boyut: tuple = (40, 40), isci_sayisi: int = 8) -> dict:
    """Profillere ait fotoğrafları PARALEL indir.

    profiller: [(url_profil, kayit_anahtari)] listesi.
    Kart çizimi sırasında ağ beklenmez; sonuçlar burada toplanır.
    Döner: {kayit_anahtari: yerel_yol}
    """
    import concurrent.futures as cf
    sonuc = {}

    def _islet(oge):
        url, anahtar = oge
        if not url:
            return anahtar, ""
        yol = onbellekten(url, boyut)
        if yol:
            return anahtar, yol
        return anahtar, getir(url, boyut)

    with cf.ThreadPoolExecutor(max_workers=isci_sayisi) as havuz:
        for anahtar, yol in havuz.map(_islet, profiller):
            if yol:
                sonuc[anahtar] = yol
    return sonuc


def ig_toplu_kontrol(kullanicilar: list, isci_sayisi: int = 6) -> set:
    """Instagram hesaplarını paralel kontrol et; YOK olanların kümesini döner."""
    import concurrent.futures as cf
    olu = set()

    def _k(k):
        return k, ig_hesap_var(f"https://www.instagram.com/{k}/")

    with cf.ThreadPoolExecutor(max_workers=isci_sayisi) as havuz:
        for k, var in havuz.map(_k, kullanicilar):
            if var is False:
                olu.add(k)
    return olu


# ------------------------------------------------------------ Instagram
IG_URL_DOSYASI = os.path.join(CACHE, "ig_url.json")


def ig_url_kaydet(url: str):
    """Tarayıcıdan alınan Instagram foto URL'sini diske yaz (browser_exec için)."""
    import json
    os.makedirs(CACHE, exist_ok=True)
    d = {}
    if os.path.exists(IG_URL_DOSYASI):
        try:
            d = json.load(open(IG_URL_DOSYASI, encoding="utf-8"))
        except Exception:
            d = {}
    if url:
        d[url] = True
    json.dump(d, open(IG_URL_DOSYASI, "w", encoding="utf-8"))


def ig_foto_kullanici(kullanici: str) -> str:
    """Instagram fotoğrafı — düz HTTP'de og:image YOK, tarayıcıdan alınan URL gerekir.

    Bu fonksiyon sadece daha önce kaydedilmiş URL'leri kullanır. Yeni profil için
    browser_exec ile og:image çekilip ig_url_kaydet() ile yazılmalıdır.
    """
    import json
    if not os.path.exists(IG_URL_DOSYASI):
        return ""
    try:
        d = json.load(open(IG_URL_DOSYASI, encoding="utf-8"))
    except Exception:
        return ""
    for u in d:
        if f"/{kullanici}/" in u or f"instagram" in u:
            return u
    return ""
