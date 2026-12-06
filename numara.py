# -*- coding: utf-8 -*-
"""Telefon numarası taraması — çok kanallı OSINT.

Kanallar:
  1. yerel   — operatör, il, hat tipi, format doğrulama (phonenumbers, offline)
  2. web     — numaranın arama motorlarında indekslenmiş hâli (ilan/forum/işletme)
  3. sosyal  — WhatsApp / Telegram / Truecaller kayıt sinyali

Dürüstlük notları (araştırma sonucu, 2026-11):
  - Truecaller/Sync.me/Epieos/NumLookup: hepsi giriş duvarı veya 403 veriyor,
    düz HTTP ile sonuç alınamıyor. Sadece "kontrol edilemedi" denir.
  - WhatsApp wa.me ve Telegram t.me/+numara: kayıtlı/kayıtsız AYNI sayfayı
    döndürüyor (ölçüldü: 225534 vs 225497 bayt). Ayrım yok → BELIRSIZ.
  - Arama motorları numarada gürültü döndürüyor: "0532 123 45 67" araması
    "Block Blast" oyununu getirdi. Bu yüzden sonuçlar elenir (aşağıya bak).
"""
import re

DURUM = {"VAR": "var", "YOK": "yok", "ENGELLENDI": "engellendi",
         "BELIRSIZ": "belirsiz", "HATA": "hata"}


# ------------------------------------------------------------ 1. yerel
def cozumle(numara: str) -> dict:
    """Numarayı çözümle: operatör, il, hat tipi. Tamamen offline."""
    import phonenumbers
    from phonenumbers import carrier, geocoder, number_type, PhoneNumberType

    sonuc = {"girdi": numara, "gecerli": False, "uluslararasi": "",
             "operator": "", "bolge": "", "tip": "", "ulke": ""}
    try:
        n = phonenumbers.parse(numara, "TR")
    except Exception:
        return sonuc
    sonuc["gecerli"] = phonenumbers.is_valid_number(n)
    sonuc["uluslararasi"] = phonenumbers.format_number(
        n, phonenumbers.PhoneNumberFormat.E164)
    sonuc["operator"] = carrier.name_for_number(n, "tr") or ""
    sonuc["bolge"] = geocoder.description_for_number(n, "tr") or ""
    sonuc["ulke"] = geocoder.region_code_for_number(n) or ""
    tipler = {PhoneNumberType.MOBILE: "mobil", PhoneNumberType.FIXED_LINE: "sabit",
              PhoneNumberType.FIXED_LINE_OR_MOBILE: "mobil/sabit",
              PhoneNumberType.TOLL_FREE: "ücretsiz", PhoneNumberType.PREMIUM_RATE: "premium",
              PhoneNumberType.VOIP: "VoIP", PhoneNumberType.PERSONAL_NUMBER: "kişisel"}
    sonuc["tip"] = tipler.get(number_type(n), "")
    return sonuc


def yerel_bicimler(numara: str) -> list[str]:
    """Numaranın arama motorlarında geçebileceği biçimler."""
    import phonenumbers

    try:
        n = phonenumbers.parse(numara, "TR")
    except Exception:
        return [numara]
    if not phonenumbers.is_valid_number(n):
        return [numara]
    e164 = phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164)
    ulke = phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.NATIONAL)
    ulus = phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    duz = re.sub(r"[^\d]", "", ulke)
    bicimler = [e164, ulus, ulke, duz, "0" + duz if not duz.startswith("0") else duz]
    # tekilleştir, boşları at
    return list(dict.fromkeys(b for b in bicimler if b))


# ------------------------------------------------------------ 2. web
# numara aramasında gürültü üreten ifadeler — sonuç bunlardan birini
# içeriyorsa ve numara geçmiyorsa çöptür
GURULTU = [
    "block blast", "oyun", "game", "download", "indir", "apk",
    "hangi ilin", "alan kodu nedir", "nerenin kodu", "operator", "operatör",
]


def web_tara(numara: str, motor_sayisi: int = 3) -> list[dict]:
    """Numarayı arama motorlarında taramayı DENER; çoğu durumda boş döner.

    ÖLÇÜM SONUCU (2026-11, düz HTTP):
      - Bing bot isteğinde arama sorgusunu tamamen yok sayıyor: `site:sahibinden.com`
        sorgusu bile YouTube yardım sayfası döndürüyor. Numarada gürültü: "0532 123 45 67"
        → "Block Blast" oyunu, "0212 444 22 22" → "212 hangi ilin kodu" haberleri.
      - Mojeek/Startpage/Brave/DDG: bot duvarı veya 429.
    Bu yüzden web kanalı tek başına güvenilmez; sonuç yalnızca numara başlık/özet/
    URL'de GERÇEKTEN geçiyorsa tutulur. Tarayıcı köprüsü (browser_exec) gerekirse
    elle yapılır — bu fonksiyon hızlı/ucuz bir ön denemedir.
    """
    import html as _html

    import requests

    H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
         "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"}
    bicimler = yerel_bicimler(numara)[:2]
    if not bicimler:
        return []
    rakamlar = [re.sub(r"[^\d]", "", b) for b in bicimler]
    sorgu = " OR ".join(f'"{b}"' for b in bicimler)

    def _t(x):
        return _html.unescape(re.sub(r"<[^>]+>", "", x)).strip() if x else ""

    sonuc, gorulen = [], set()
    motorlar = [
        ("bing", "https://www.bing.com/search", {"q": sorgu}, "b_algo"),
        ("mojeek", "https://www.mojeek.com/search", {"q": bicimler[0]}, None),
        ("yahoo", "https://search.yahoo.com/search", {"p": bicimler[0]}, "algo"),
    ]
    for motor, adres, prm, sinif in motorlar[:motor_sayisi]:
        try:
            r = requests.get(adres, params=prm, headers=H, timeout=20)
        except Exception:
            continue
        if r.status_code != 200:
            continue
        if sinif:
            bloklar = re.findall(rf'<(?:li|div)[^>]*class="[^"]*{sinif}[^"]*"[^>]*>'
                                 rf'.*?</(?:li|div)>', r.text, re.S)
        else:
            bloklar = re.findall(r"<li[^>]*>.*?</li>", r.text, re.S)
        for b in bloklar:
            cite = re.search(r"<cite[^>]*>(.*?)</cite>", b, re.S)
            bas = re.search(r"<h2[^>]*>(.*?)</h2>", b, re.S)
            snip = re.search(r"<p[^>]*>(.*?)</p>", b, re.S)
            url = _t(cite.group(1) if cite else "")
            baslik = _t(bas.group(1) if bas else "")
            ozet = _t(snip.group(1) if snip else "")
            if not url or "bing.com/ck" in url or url in gorulen:
                continue
            havuz = re.sub(r"[^\d]", "", baslik + ozet + url)
            if not any(rk in havuz for rk in rakamlar):
                continue      # numara geçmiyorsa bu sonuç numaraya ait değildir
            gorulen.add(url)
            sonuc.append({"kaynak": motor,
                          "url": url if url.startswith("http") else "https://" + url,
                          "baslik": baslik[:110], "ozet": ozet[:160]})
    return sonuc


# ------------------------------------------------------------ 3. sosyal
def sosyal_kontrol(numara: str) -> list[dict]:
    """WhatsApp / Telegram / Truecaller kayıt kontrolü.

    DİKKAT: Bu üçü de kayıtlı/kayıtsız ayrımı YAPMIYOR (ölçüldü).
    Fonksiyon yine de çalışır ama BELIRSIZ döner — kullanıcıya "bilinmiyor"
    demek, "yok" demekten dürüsttür.
    """
    import requests

    H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"}
    try:
        import phonenumbers
        n = phonenumbers.parse(numara, "TR")
        e164 = phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164)
        duz = e164.lstrip("+")
    except Exception:
        return []

    testler = [
        ("whatsapp", f"https://wa.me/{duz}"),
        ("telegram", f"https://t.me/+{duz}"),
    ]
    sonuc = []
    for ad, url in testler:
        try:
            r = requests.get(url, headers=H, timeout=15)
            sonuc.append({"kanal": ad, "durum": "BELIRSIZ",
                          "not": "kayıtlı/kayıtsız aynı sayfayı döndürüyor",
                          "url": url})
        except Exception as e:
            sonuc.append({"kanal": ad, "durum": "HATA",
                          "not": type(e).__name__, "url": url})
    return sonuc


# ------------------------------------------------------------ hepsi
def tara(numara: str, web: bool = True) -> dict:
    """Tam tarama: yerel + sosyal + (opsiyonel) web."""
    yerel = cozumle(numara)
    rapor = {"yerel": yerel, "sosyal": sosyal_kontrol(numara),
             "web": [], "bicimler": yerel_bicimler(numara)}
    if web and yerel["gecerli"]:
        rapor["web"] = web_tara(numara)
    return rapor


def ozet(rapor: dict) -> dict:
    """Durum sayıları + kontrol edilemeyen kanallar."""
    web = len(rapor.get("web", []))
    sosyal_var = sum(1 for s in rapor.get("sosyal", []) if s["durum"] == "VAR")
    sosyal_belirsiz = sum(1 for s in rapor.get("sosyal", []) if s["durum"] == "BELIRSIZ")
    return {
        "web_sonuc": web,
        "sosyal_var": sosyal_var,
        "sosyal_belirsiz": sosyal_belirsiz,
        "kontrol_edilemeyen": ["Truecaller (giriş duvarı)", "Sync.me (403)",
                               "Epieos (403)", "NumLookup (404)"],
    }


if __name__ == "__main__":
    import json
    import sys
    num = sys.argv[1] if len(sys.argv) > 1 else "+905321234567"
    r = tara(num, web="--web" in sys.argv)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    print()
    print("ÖZET:", json.dumps(ozet(r), ensure_ascii=False))
