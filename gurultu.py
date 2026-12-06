# -*- coding: utf-8 -*-
"""Gürültü filtresi — aynı isimli YANLIŞ kişileri ayıklar.

Sorun: "Ayşe Yılmaz" aramasında 58 kart geliyor, çoğu başka insanlar.
"Ayşe Yılmaz" Türkiye'de nadir değil; arama motoru her eşleşmeyi getiriyor.

Bu modül isim eşleşmesinin ÖTESİNE bakıp her profile 0-100 arası bir
"aidiyet puanı" verir. Sinyaller:

  + Türkçe isim yapısı tutuyor mu (ad tek parça, soyad tek parça)
  + Başlık/bio'da ad VE soyad birlikte geçiyor mu (en güçlü sinyal)
  + Kullanıcı adında soyadın tamamı var mı
  + Şehir bağlamı (kullanıcı şehir verdiyse)
  - Ad benzer ama FARKLI (Ali Berk Yılmaz ≠ Ayşe Yılmaz — ikinci ad varsa düşür)
  - Hesap ölü/boş (0 gönderi, 0 takipçi)
  - Bot göstergesi (takipçi/takip oranı aşırı dengesiz)
  - Jenerik kullanıcı adı (soyad yok, sadece ad)

Kritik kural: bu filtre yanlış kişiyi "kesin bu" diye sunmamalı. Skor
yüksek olsa bile `kesin` demez; sadece SIRALAR ve düşükleri ayırır.
"""

from __future__ import annotations

import re

# İkinci ad / farklı kişi göstergesi: araya başka isim girmiş
_IKINCI_AD_ONEK = ("berk", "can", "caner", "han", "su", "nur", "ece", "efe",
                   "kerem", "mert", "burak", "emre", "arda", "kaan", "deniz")


def _sad(s: str) -> str:
    if not s:
        return ""
    s = (s.replace("İ", "i").replace("I", "i").replace("ı", "i")
          .replace("Ş", "s").replace("ş", "s").replace("Ğ", "g").replace("ğ", "g")
          .replace("Ü", "u").replace("ü", "u").replace("Ö", "o").replace("ö", "o")
          .replace("Ç", "c").replace("ç", "c").lower())
    return re.sub(r"[^a-z0-9]", "", s)


def _kelimeler(s: str) -> list[str]:
    if not s:
        return []
    s = (s.replace("İ", "i").replace("I", "i").replace("ı", "i")
          .replace("Ş", "s").replace("ş", "s").replace("Ğ", "g").replace("ğ", "g")
          .replace("Ü", "u").replace("ü", "u").replace("Ö", "o").replace("ö", "o")
          .replace("Ç", "c").replace("ç", "c").lower())
    return [x for x in re.split(r"[^a-z0-9]+", s) if x]


def aidiyet(p, isim: str, sehir: str | None = None) -> dict:
    """Profile aidiyet puanı (0-100) + gerekçe listesi.

    p: Profil nesnesi (tur, kullanici, baslik, bio, takipci, takip, gonderi, gizli)
    isim: aranan ad soyad
    sehir: opsiyonel şehir bağlamı

    Döner: {"puan": int, "grup": "yüksek"|"orta"|"düşük", "neden": [str, ...]}
    """
    neden: list[str] = []
    puan = 30  # taban: isim zaten arama motorundan eşleşmiş geliyor

    parcalar = [x for x in isim.split() if x.strip()]
    if len(parcalar) < 2:
        return {"puan": 30, "grup": "orta", "neden": ["tek kelime isim — ayrım zayıf"]}
    ad_k, soyad_k = parcalar[0], parcalar[-1]
    ad, soyad = _sad(ad_k), _sad(soyad_k)

    k = _sad(p.kullanici or "")
    baslik_kelime = _kelimeler(p.baslik or "")
    bio_kelime = _kelimeler(p.bio or "")
    baslik = _sad(p.baslik or "")
    bio = _sad(p.bio or "")

    # ---------------------------------------------------------- güçlü sinyaller
    # 1. Başlıkta ad VE soyad birlikte — en güçlü sinyal (+25)
    if ad in baslik and soyad and soyad[:4] in baslik:
        puan += 25
        neden.append("başlıkta ad+soyad birlikte")

    # 2. Bio'da ad VE soyad (+12)
    if ad in bio and soyad and soyad[:4] in bio:
        puan += 12
        neden.append("bio'da ad+soyad")

    # 3. Kullanıcı adında soyadın TAMAMI (+20)
    if soyad and soyad in k:
        puan += 20
        neden.append("kullanıcı adında soyad tam")
    # 4. Kullanıcı adında soyadın ilk 4 harfi (+12)
    elif soyad and len(soyad) >= 4 and soyad[:4] in k:
        puan += 12
        neden.append("kullanıcı adında soyad kısmi")
    # 5. Kullanıcı adında ad var ama soyad yok (+4) — jenerik olabilir
    elif ad and ad in k:
        puan += 4
        neden.append("kullanıcı adında sadece ad (jenerik olabilir)")
    else:
        puan -= 15
        neden.append("kullanıcı adı ad/soyad içermiyor")

    # ---------------------------------------------------------- cezalar
    # 6. Farklı kişi: başlıkta araya ikinci bir isim girmiş
    #    "Ali Berk Yılmaz" ≠ "Ayşe Yılmaz"
    # 6. Farklı kişi: başlıktaki AD-SOYAD arasında başka isim var mı?
    #    "Ali Yurdagül YILMAZ" / "Demet Ayşe Yılmaz" ≠ "Ayşe Yılmaz"
    #    Kural: başlıkta ad ve soyad arasında kalan kelime sayısı 0 olmalı.
    isim_kelime = [x for x in [ad] + _kelimeler(soyad_k) if x]
    soyad_kel = _kelimeler(soyad_k)
    if baslik_kelime and ad in baslik_kelime:
        i_ad = baslik_kelime.index(ad)
        # soyadın geçtiği ilk konum (ad'dan SONRA)
        i_soy = -1
        for j in range(i_ad + 1, len(baslik_kelime)):
            if soyad_kel and baslik_kelime[j].startswith(soyad_kel[-1][:4]):
                i_soy = j
                break
        if i_soy > i_ad + 1:
            ara = baslik_kelime[i_ad + 1:i_soy]
            # Araya isim girmişse bu BAŞKA BİR KİŞİDİR. Sadece ceza vermek
            # yetmez — artı puanlar toplamı yukarı çekiyor. Tavan uygula.
            puan = min(puan, 35)
            neden.append(f"başlıkta araya isim girmiş ({' '.join(ara[:2])}) — farklı kişi")
        # ad'ın ÖNÜNDE başka bir ad varsa ("Demet Ayşe Yılmaz") — ad tek başına değil
        elif i_ad > 0:
            once = baslik_kelime[max(0, i_ad - 1):i_ad]
            if once and once[0] not in isim_kelime and len(once[0]) >= 3:
                puan = min(puan, 35)
                neden.append(f"ad başta değil ('{once[0]} {ad_k}') — farklı kişi")

    # 7. Ad benzer ama farklı: kullanıcı adı adın DEVAMI ile başlıyor
    #    "anilberk" ≠ "anil"
    if k.startswith(ad) and len(k) > len(ad) + 2:
        devam = k[len(ad):]
        if devam in _IKINCI_AD_ONEK:
            puan -= 20
            neden.append(f"kullanıcı adı ad+ikinci ad ({devam}) — farklı kişi")

    # 8. Şehir bağlamı
    if sehir:
        seh = _sad(sehir)
        if seh and (seh in baslik or seh in bio or seh in k):
            puan += 15
            neden.append(f"şehir eşleşti ({sehir})")
        else:
            puan -= 8
            neden.append(f"şehir belirtilmemiş ({sehir} yok)")

    # 9. Ölü/boş hesap
    try:
        tk = int(p.takipci) if p.takipci else 0
        tp = int(p.takip) if p.takip else 0
        gd = int(p.gonderi) if p.gonderi else 0
    except (TypeError, ValueError):
        tk = tp = gd = 0
    if tk == 0 and tp == 0 and gd == 0:
        # Varyant denemesinden gelen profillerde (kaynak="varyant-denemesi")
        # başlık/sayı HİÇ çekilmez — "var mı" kontrolü yapıldı sadece.
        # Bu yüzden veri yokluğu ceza değil, sadece bilgi eksikliğidir.
        if getattr(p, "kaynak", "") == "varyant-denemesi" or not (p.baslik or "").strip():
            neden.append("detay çekilmedi (varyant denemesi)")
        else:
            puan -= 10
            neden.append("boş hesap (0 takipçi/takip/gönderi)")
    else:
        # 10. Bot/şişirme göstergesi: çok takipçi, neredeyse hiç takip yok
        if tk >= 5000 and tp <= 20:
            puan -= 12
            neden.append("takipçi/takip dengesiz — bot olabilir")
        # gerçek kişi göstergesi: makul oran
        elif 30 <= tk <= 20000 and tp > 0:
            oran = tp / max(tk, 1)
            if 0.2 <= oran <= 5:
                puan += 6
                neden.append("takipçi/takip oranı gerçek kişiyle uyumlu")

    # 11. Gizli hesap hafif artı — gerçek kişiler sık gizler, botlar gizlemez
    if getattr(p, "gizli", False):
        puan += 5
        neden.append("gizli hesap (gerçek kişi eğilimi)")

    puan = max(0, min(100, puan))
    # "Farklı kişi" işareti varsa hiçbir artı puan onu yükseltmesin.
    if any("farklı kişi" in n for n in neden):
        puan = min(puan, 35)
    if puan >= 65:
        grup = "yüksek"
    elif puan >= 40:
        grup = "orta"
    else:
        grup = "düşük"
    return {"puan": puan, "grup": grup, "neden": neden}


def sirala(profiller, isim: str, sehir: str | None = None):
    """Profilleri aidiyet puanına göre sırala; her birine `_aidiyet` ekler."""
    for p in profiller:
        p._aidiyet = aidiyet(p, isim, sehir)
    return sorted(profiller, key=lambda p: -p._aidiyet["puan"])
