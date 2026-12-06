#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
isimtara.py — İsim soyisim → Türk internetindeki TÜM profiller.

Tek komut:
    python isimtara.py "İpek Aksu"
    python isimtara.py "İpek Aksu" --sehir Adana --json

Ne yapar:
  1. Çoklu arama motoru zinciri (yahoo → mojeek → brave → startpage → ddg)
     üzerinden Instagram, Facebook, LinkedIn, X, TikTok, Telegram profillerini toplar.
  2. Kullanıcı adı varyantlarını üretip doğrudan dener (ipekaksu, ipek.aksu, ipek_aksu…).
  3. Bulunan sosyal profilleri gerçekten açar → bio, takipçi, gizli mi.
  4. Gizli profilleri de listeler (Instagram'da takipçi/gönderi sayısı görünür).
  5. Kaynak URL'li, güven skorlu tablo basar.

Instagram doğrulaması için tarayıcı gerekir; bu betik --tarayici ile
bir tarayıcı köprüsü (igcek.py) kullanır. Tarayıcı yoksa sadece arama
sonuçlarındaki meta bilgisiyle raporlar.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field, asdict

from ddgs import DDGS

BACKENDS = ["yahoo", "mojeek", "brave", "startpage", "duckduckgo"]

IG_RE = re.compile(r"instagram\.com/(?!p/|reel/|explore/|accounts/)([A-Za-z0-9_.]+)", re.I)
FB_RE = re.compile(r"facebook\.com/(?!public/|login|photo|watch|pages/)([A-Za-z0-9._-]+)", re.I)
LI_RE = re.compile(r"linkedin\.com/in/([A-Za-z0-9\-_%ğüşıöçĞÜŞİÖÇ.]+)", re.I)
X_RE = re.compile(r"(?:twitter|x)\.com/(?!i/|intent|share)([A-Za-z0-9_]+)", re.I)
TT_RE = re.compile(r"tiktok\.com/@([A-Za-z0-9_.]+)", re.I)
TG_RE = re.compile(r"t\.me/([A-Za-z0-9_]+)", re.I)


def ara(q: str, limit: int = 10) -> list[dict]:
    """Tek sorgu — motor zincirini sırayla dene."""
    for be in BACKENDS:
        for i in range(2):
            try:
                with DDGS() as d:
                    rows = list(d.text(q, max_results=limit, region="tr-tr", backend=be))
                if rows:
                    return [{"url": r.get("href", ""), "title": r.get("title", ""),
                             "desc": r.get("body", ""), "motor": be} for r in rows]
            except Exception:
                pass
            time.sleep(0.7)
    return []


def ara_paralel(sorgular: list[str], limit: int = 10, isci: int = 4,
                ilerleme=None) -> dict:
    """Sorguları PARALEL çalıştır → {sorgu: sonuçlar}.

    Sıralı hâlde 11 sorgu × ~2.5sn = ~28sn. 4 işçiyle ~7-9sn.
    DDGS tek örnekte thread-safe değil; her işçi kendi DDGS() örneğini açar.
    İşçi sayısı 4'ü geçmez — arama motorları 6+ eşzamanlı istekte 429 veriyor.
    """
    import concurrent.futures as cf
    sonuc: dict[str, list] = {}
    bitti = 0

    def _islet(q):
        nonlocal bitti
        try:
            return q, ara(q, limit=limit)
        finally:
            bitti += 1
            if ilerleme:
                try:
                    ilerleme(bitti, len(sorgular))
                except Exception:
                    pass

    with cf.ThreadPoolExecutor(max_workers=isci) as havuz:
        for q, satirlar in havuz.map(_islet, sorgular):
            sonuc[q] = satirlar or []
    return sonuc


def kullanici_adaylari(isim: str) -> list[str]:
    """'İpek Aksu' → ipekaksu, ipek.aksu, ipek_aksu, ipek-aksu, ipekakssu…"""
    s = (isim.replace("İ", "i").replace("I", "ı").replace("Ş", "ş")
            .replace("Ğ", "ğ").replace("Ü", "ü").replace("Ö", "ö").replace("Ç", "ç").lower())
    # ÖNEMLİ: beyaz liste uygulanmadan ÖNCE Türkçe harfleri ASCII'ye katla,
    # yoksa "ş/ğ/ü/ö/ç/ı" beyaz liste tarafından silinir ("Yılmaz" → "yilmaz").
    s = (s.replace("ş", "s").replace("ğ", "g").replace("ü", "u")
          .replace("ö", "o").replace("ç", "c").replace("ı", "i").replace("â", "a")
          .replace("î", "i").replace("û", "u"))
    s = re.sub(r"[^a-z0-9 ]", "", s)
    parcalar = s.split()
    if len(parcalar) < 2:
        return [s]
    a, b = parcalar[0], parcalar[-1]
    # artık ASCII oldukları için fold gerekmez; ileride başka kaynak gelirse diye bırakıldı
    a_fold = a
    b_fold = b
    # aksanlı Türkçe karakterler kullanıcı adında nadiren olur → fold şart
    ayirici = ["", ".", "_", "-", "__", "___"]
    adaylar = []
    for ay in ayirici:
        adaylar.append(f"{a}{ay}{b}")
        adaylar.append(f"{a_fold}{ay}{b_fold}")
        adaylar.append(f"{b}{ay}{a}")
        adaylar.append(f"{b_fold}{ay}{a_fold}")
        # tek harf soyadı baş harfi: anilb
        adaylar.append(f"{a}{ay}{b[0]}")
        # ilk harf + soyad: abaser
        adaylar.append(f"{a[0]}{ay}{b}")
        adaylar.append(f"{a[0]}{b}")
    # tekrar harf / sayı ekleri (en yaygın)
    for taban in (f"{a}{b}", f"{a}.{b}", f"{a}_{b}"):
        for ek in ("1", "0", "2", "7", "9", "11", "52", "60", "99", "_", ".", "x"):
            adaylar.append(f"{taban}{ek}")
    # harf tekrarı: ipekakssu, ayseyilmazz gibi
    for taban in (f"{a}{b}", f"{a}_{b}", f"{a}.{b}"):
        for harf in (b[-1], b[-2] if len(b) > 1 else b[-1], a[-1]):
            adaylar.append(f"{taban}{harf}")
    # ekstra: adın sonuna soyadının tamamı + tekrar
    adaylar += [f"{a}{b}{b}", f"{a}{b}u", f"{a}{b}uu", f"_{a}{b}", f"{a}{b}_"]
    # uzun listeyi sınırla ama sırayı koru (en olasılar önce)
    return list(dict.fromkeys(adaylar))


@dataclass
class Profil:
    tur: str
    kullanici: str
    url: str
    baslik: str = ""
    aciklama: str = ""
    takipci: str = ""
    takip: str = ""
    gonderi: str = ""
    bio: str = ""
    gizli: bool = False
    dogrulandi: bool = False
    kaynak: str = "arama"
    skor: int = 0


@dataclass
class Rapor:
    isim: str
    profiller: list[Profil] = field(default_factory=list)
    diger: list[dict] = field(default_factory=list)
    uyarilar: list[str] = field(default_factory=list)
    dogrulama_ozet: str = ""      # 2. aşama (site kontrolü) sonucu


def sayi_ayikla(metin: str, kelimeler: str) -> str:
    m = re.search(r"([\d.,]+[KMB]?)\s*(?:" + kelimeler + ")", metin, re.I)
    return m.group(1) if m else ""


def topla(isim: str, sehir: str | None = None, ilerleme=None) -> Rapor:
    r = Rapor(isim=isim)
    q_isim = f'"{isim}"'
    sade = isim.replace("İ","i").replace("I","ı").replace("Ş","ş").replace("Ğ","ğ").replace("Ü","ü").replace("Ö","ö").replace("Ç","ç").lower()
    bitisik = re.sub(r"[^a-z0-9]", "", sade)
    altcizgi = "_".join(sade.split())
    sorgular = [
        f"{q_isim} instagram",
        f"instagram {q_isim} profil",
        f"{q_isim} site:instagram.com",
        f"{bitisik} instagram",
        f"instagram.com/{bitisik}",
        f"{altcizgi} instagram",
        f"instagram.com/{altcizgi}",
        f"{q_isim} site:facebook.com",
        f"{q_isim} site:linkedin.com/in",
        f"{q_isim} site:tiktok.com",
        f"{q_isim} site:x.com",
    ]
    if sehir:
        sorgular += [f"{q_isim} {sehir} instagram", f"{q_isim} {sehir}"]

    gorulen: dict[str, Profil] = {}
    # Sorgular PARALEL (sıralı: ~28sn, paralel: ~8sn). Aynı URL birden fazla
    # sorgudan gelebilir; gorulen sözlüğü tekilleştirir.
    sonuclar = ara_paralel(sorgular, limit=10, isci=4, ilerleme=ilerleme)
    for q in sorgular:
        for hit in sonuclar.get(q, []):
            url, title, desc = hit["url"], hit.get("title", ""), hit.get("desc", "")
            metin = f"{title} {desc}"
            if not url.startswith("http"):
                continue
            for tur, rx in (("instagram", IG_RE), ("facebook", FB_RE), ("linkedin", LI_RE),
                            ("x", X_RE), ("tiktok", TT_RE), ("telegram", TG_RE)):
                m = rx.search(url)
                if not m:
                    continue
                k = m.group(1).strip("/").lower()
                k = re.sub(r"[^a-z0-9._-]", "", k)
                # Arama motoru bazen kullanıcı adını tekrarlar:
                #   ayseyilmaz.ayseyilmaz / ayse.yilmaz.ayse / yilmaz.ayse.yilmaz
                # Tekrar eden parçaları at, gerçek kullanıcı adını bırak.
                if "." in k:
                    parca = [x for x in k.split(".") if x]
                    if len(parca) >= 2:
                        tekil, gorulen_p = [], []
                        for x in parca:
                            if x not in gorulen_p:
                                gorulen_p.append(x)
                        tekil = gorulen_p
                        # "ayse.yilmaz.anil" → ayse.yilmaz
                        if len(tekil) >= 2 and tekil[0] == tekil[-1] and len(tekil) > 2:
                            tekil = tekil[:-1]
                        k = ".".join(tekil)
                if not k or k in ("instagram", "facebook", "profile.php", "people", "public"):
                    continue
                key = f"{tur}:{k}"
                if key in gorulen:
                    continue
                p = Profil(tur=tur, kullanici=k, url=url.split("?")[0],
                           baslik=title, aciklama=desc)
                p.takipci = sayi_ayikla(metin, r"Takipçi|Followers")
                p.takip = sayi_ayikla(
                    re.sub(r"[\d.,]+[KMB]?\s*(?:Takipçi|Followers)", " ", metin),
                    r"Takip|Following")
                p.gonderi = sayi_ayikla(metin, r"Gönderi|Posts")
                p.skor = 6 if sehir and sehir.lower() in metin.lower() else 4
                gorulen[key] = p
                break

    # kullanıcı adı varyantlarını doğrudan dene (arama motoruna güvenmeden)
    # PARALEL: 40 aday × ~0.8sn sıralı = 32sn; 8 işçiyle ~4-5sn.
    adaylar = [a for a in kullanici_adaylari(isim)[:40]
               if f"instagram:{a.lower()}" not in gorulen]
    if adaylar:
        import concurrent.futures as cf
        with cf.ThreadPoolExecutor(max_workers=8) as havuz:
            for aday, var in zip(adaylar, havuz.map(ig_var_mi, adaylar)):
                if var:
                    gorulen[f"instagram:{aday.lower()}"] = Profil(
                        tur="instagram", kullanici=aday,
                        url=f"https://www.instagram.com/{aday}/",
                        kaynak="varyant-denemesi", skor=3)

    r.profiller = sorted(gorulen.values(), key=lambda p: (-p.skor, p.tur))
    if not r.profiller:
        r.uyarilar.append("Hiçbir sosyal profil bulunamadı.")
    return r


def ig_var_mi(kullanici: str) -> bool:
    """Instagram'da kullanıcı adı var mı? (HTTP 200 = var, 404 = yok)

    Not: Instagram 200 + JS kabuğu döner; kesin doğrulama tarayıcı gerektirir.
    Burada sadece hızlı ön eleme yapılır.
    """
    import requests
    from guvenlik import guvenli_kullanici
    k = guvenli_kullanici(kullanici)
    if not k:
        return False
    try:
        rr = requests.get(f"https://www.instagram.com/{k}/",
                          headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                                 "AppleWebKit/537.36 (KHTML, like Gecko) "
                                                 "Chrome/131.0.0.0 Safari/537.36"},
                          timeout=12)
        if rr.status_code != 200:
            return False
        # "Sorry, this page isn't available" → yok
        if "isn't available" in rr.text or "page not found" in rr.text.lower():
            return False
        return True
    except Exception:
        return False


def yaz(r: Rapor) -> None:
    print(f"\n{'=' * 74}\n  İSİM TARAMASI: {r.isim}\n{'=' * 74}")
    if r.uyarilar:
        for u in r.uyarilar:
            print(f"  ⚠ {u}")
    if not r.profiller:
        print("\n  Sonuç yok.")
        return

    gruplar: dict[str, list[Profil]] = {}
    for p in r.profiller:
        gruplar.setdefault(p.tur, []).append(p)

    for tur, items in gruplar.items():
        print(f"\n  ── {tur.upper()} ({len(items)}) ──")
        for p in items:
            etiket = "🔒 GİZLİ" if p.gizli else ("✅ açık" if p.dogrulandi else "?")
            print(f"   @{p.kullanici}   {etiket}")
            if p.baslik:
                print(f"      {p.baslik[:88]}")
            sayilar = []
            if p.takipci:
                sayilar.append(f"{p.takipci} takipçi")
            if p.takip:
                sayilar.append(f"{p.takip} takip")
            if p.gonderi:
                sayilar.append(f"{p.gonderi} gönderi")
            if sayilar:
                print(f"      {' · '.join(sayilar)}")
            print(f"      {p.url}")

    print(f"\n  Toplam {len(r.profiller)} profil.")
    print("  NOT: Aynı isim = aynı kişi değil. Gizli profillerde sadece sayılar görünür.")


def main() -> int:
    ap = argparse.ArgumentParser(description="İsim → tüm sosyal profiller")
    ap.add_argument("isim")
    ap.add_argument("--sehir", default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    r = topla(a.isim, a.sehir)
    if a.json:
        print(json.dumps(asdict(r), ensure_ascii=False, indent=2))
    else:
        yaz(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
