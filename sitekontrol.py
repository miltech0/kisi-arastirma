# -*- coding: utf-8 -*-
"""Kullanıcı adı varyantlarını sitelerde kontrol et.

Üç durum ayrımı:
  VAR        → hesap bulundu (site kurallarına göre doğrulandı)
  YOK        → hesap yok
  ENGELLENDI → site erişimi engelledi (Cloudflare/403/captcha) — hesap VAR OLABİLİR
  BELIRSIZ   → sayfa açıldı ama var/yok ayrımı yapılamadı
  HATA       → ağ hatası
"""
import sys, time
sys.path.insert(0, '.')
import requests
from sitekurallari import (KURALLAR, ENGELLI_SITELER, kontrol, VAR, YOK,
                           ENGELLENDI, BELIRSIZ, HATA, DURUM_ETIKET)

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
     "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"}


def guvenilir_aday(kullanici: str, isim: str, en_az: int = 8) -> bool:
    """Kullanıcı adı, aranan kişiye ait olma ihtimali yüksek mi?

    "anilb" (5), "abaser" (6), "anil-b" gibi kısa/jenerik adlar başka insanlara
    aittir — sitelerde "var" çıkar ama YANLIŞ KİŞİDİR. Bunları doğrulama
    listesine almamak için:
      - ad uzunluğu en az `en_az` olmalı (ayraçlar hariç)
      - ad VEYA soyadın tamamı (en az 4 harfi) içinde olmalı
    """
    import re as _re

    def _fold(s):
        # Türkçe harfler ÖNCE katlanmalı — aksi halde 'Yılmaz' → 'yılmaz' kalır
        # ve 'baser' aramaları hiç tutmaz.
        for a, b in (("ı", "i"), ("ş", "s"), ("ğ", "g"), ("ü", "u"),
                     ("ö", "o"), ("ç", "c"), ("â", "a"), ("î", "i"), ("û", "u")):
            s = s.replace(a, b)
        return s.lower()

    k = _re.sub(r"[._\-]", "", _fold(kullanici))
    if len(k) < en_az:
        return False
    parcalar = [p for p in _re.split(r"\s+", _fold(isim.strip())) if len(p) >= 3]
    if not parcalar:
        return False
    ad = parcalar[0]
    soyad = parcalar[-1] if len(parcalar) > 1 else ""
    ad_ok = ad[:4] in k
    soyad_ok = len(soyad) >= 4 and soyad[:4] in k
    return soyad_ok or (ad_ok and len(k) >= en_az + 2)


def tara(kullanicilar, kategoriler=None, hepsi=False):
    """Her kullanıcı adını her kuralda dene.

    hepsi=False → sadece VAR/YOK döner (GUI için hızlı yol)
    hepsi=True  → engellendi/belirsiz/hata da döner (raporlama)
    """
    import threading
    kurallar = [k for k in KURALLAR if not kategoriler or k.kategori in kategoriler]
    isler = [(kural, kul) for kural in kurallar for kul in kullanicilar]
    if not isler:
        return []
    sonuc = []
    kilit = threading.Lock()
    # Her işçünün KENDİ Session'ı — requests.Session thread-safe DEĞİL,
    # paylaşılan oturum eşzamanlı isteklerde çerez/bağlantı havuzunu bozar.
    yerel = threading.local()

    def _oturum():
        o = getattr(yerel, "s", None)
        if o is None:
            o = requests.Session()
            o.headers.update(H)
            yerel.s = o
        return o

    def _islet(is_):
        kural, kul = is_
        try:
            durum, detay = kontrol(kural, kul, _oturum())
        except Exception as e:                       # ağ hatası tek işi düşürsün
            durum, detay = HATA, f"{type(e).__name__}"
        return kural, kul, durum, detay

    # PARALEL: 12 kural × 6 kullanıcı sıralı ~29sn idi (her istekte 0.4sn sleep).
    # 6 işçiyle ~5-6sn. Site başına eşzamanlılık 1 olduğu için ban riski artmaz.
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(max_workers=6) as havuz:
        for kural, kul, durum, detay in havuz.map(_islet, isler):
            if hepsi or durum in (VAR, YOK):
                with kilit:
                    sonuc.append({"site": kural.ad, "kullanici": kul,
                                  "durum": durum, "detay": detay,
                                  "url": kural.url.replace("{kullanici}", kul),
                                  "kategori": kural.kategori})
    return sonuc


def ozet(sonuclar):
    """Durum sayıları + kontrol edilemeyen siteler."""
    sayim = {VAR: 0, YOK: 0, ENGELLENDI: 0, BELIRSIZ: 0, HATA: 0}
    for s in sonuclar:
        sayim[s["durum"]] = sayim.get(s["durum"], 0) + 1
    return {"sayim": sayim, "kontrol_edilemeyen": dict(ENGELLI_SITELER)}


if __name__ == "__main__":
    kuls = sys.argv[1:] or ["ayseyilmaz"]
    sonuc = tara(kuls, hepsi=True)
    print(f"{'SITE':14s} {'KULLANICI':20s} {'DURUM':11s} DETAY")
    print("-" * 76)
    for s in sonuc:
        isaret = {"VAR": "✓", "YOK": "·", "ENGELLENDI": "!", "BELIRSIZ": "?", "HATA": "x"}[s["durum"]]
        print(f"{isaret} {s['site']:12s} {s['kullanici']:20s} "
              f"{DURUM_ETIKET[s['durum']]:11s} {s['detay'][:30]}")
    o = ozet(sonuc)
    print("-" * 76)
    print(f"BULUNAN {o['sayim'][VAR]} | YOK {o['sayim'][YOK]} | "
          f"ENGELLENDI {o['sayim'][ENGELLENDI]} | BELIRSIZ {o['sayim'][BELIRSIZ]}")
    print(f"KONTROL EDİLEMEYEN ({len(ENGELLI_SITELER)}): "
          f"{', '.join(list(ENGELLI_SITELER)[:8])}…")
