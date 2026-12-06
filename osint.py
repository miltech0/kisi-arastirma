#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
osint.py — Kişi / domain / e-posta açık kaynak araştırma aracı.

Kullanım:
    python osint.py kisi "Selen Aydoğmuş" --sehir Adana
    python osint.py kisi "Ahmet Yılmaz" --sirket "X A.Ş." --derin
    python osint.py domain ornek-site.com
    python osint.py eposta info@ornek-site.com
    python osint.py kisi "Ad Soyad" --json > rapor.json

Arama motoru: ddgs (meta-search) — API anahtarı gerekmez.

İlkeler:
  - Yalnızca AÇIK kaynak. Login/parola gerektiren hiçbir yere girilmez.
  - Her bulgu KAYNAK URL'si ile raporlanır.
  - Aynı isimli farklı kişileri ayırmak için bağlam skoru (şehir/şirket/meslek).
  - "Yok" sonucu da bilgidir: bulunamadıysa bunu net söyler.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field, asdict

import requests

TIMEOUT = 20
SLEEP = 1.5


# ---------------------------------------------------------------- metin yardımı
def tr_lower(s: str) -> str:
    return (s.replace("İ", "i").replace("I", "ı")
             .replace("Ş", "ş").replace("Ğ", "ğ")
             .replace("Ü", "ü").replace("Ö", "ö").replace("Ç", "ç").lower())


FOLD_TABLE = str.maketrans("ıİşŞğĞüÜöÖçÇ", "iissgguuoo cc".replace(" ", ""))


def fold(s: str) -> str:
    """Aksan sadeleştirme: 'Aydoğmuş' -> 'aydogmus'."""
    s = unicodedata.normalize("NFKD", tr_lower(s).translate(FOLD_TABLE))
    return "".join(c for c in s if not unicodedata.combining(c))


def name_variants(name: str) -> list[str]:
    """Selen/Selin, aksanlı/aksansız yazım varyantları."""
    parts = name.split()
    out = {name}
    for i, p in enumerate(parts):
        for a, b in (("Selen", "Selin"), ("Selin", "Selen")):
            if a in p:
                q = list(parts)
                q[i] = p.replace(a, b, 1)
                out.add(" ".join(q))
        f = fold(p)
        if f and f != tr_lower(p):
            q = list(parts)
            q[i] = f.capitalize()
            out.add(" ".join(q))
    return sorted(v for v in out if len(v) > 3)[:10]


# ---------------------------------------------------------------- modeller
@dataclass
class Bulgu:
    kaynak: str
    baslik: str
    url: str
    aciklama: str = ""
    guven: str = "orta"
    skor: int = 0
    etiketler: list[str] = field(default_factory=list)


@dataclass
class Rapor:
    sorgu: str
    tur: str
    varyantlar: list[str] = field(default_factory=list)
    bulgular: list[Bulgu] = field(default_factory=list)
    uyarilar: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- arama motoru
BACKENDS = ["yahoo", "mojeek", "brave", "startpage", "duckduckgo"]


def ara(q: str, limit: int = 10, deneme: int = 2) -> list[dict]:
    """Çoklu motor zinciri: yahoo → mojeek → brave → startpage → ddg.

    ddgs tek motorla çalışmaz: DDG bot duvarı, Mojeek boş döner, Startpage
    bağlantı hatası verir. Her sorgu için sırayla denenir, ilk dolu yanıt alınır.
    """
    from ddgs import DDGS
    for be in BACKENDS:
        for i in range(deneme):
            try:
                with DDGS() as d:
                    rows = list(d.text(q, max_results=limit, region="tr-tr", backend=be))
                if rows:
                    return [{"url": r.get("href", ""), "title": r.get("title", ""),
                             "desc": r.get("body", ""), "motor": be} for r in rows]
            except Exception:
                pass
            time.sleep(0.8 * (i + 1))
    return []


# ---------------------------------------------------------------- sınıflandırma
LINKEDIN_IN = re.compile(r"linkedin\.com/in/", re.I)
SOSYAL = {
    "instagram": re.compile(r"instagram\.com/(?!p/|explore/|reel/)([A-Za-z0-9_.]+)", re.I),
    "x/twitter": re.compile(r"(?:twitter|x)\.com/([A-Za-z0-9_]+)", re.I),
    "tiktok": re.compile(r"tiktok\.com/@([A-Za-z0-9_.]+)", re.I),
    "telegram": re.compile(r"t\.me/([A-Za-z0-9_]+)", re.I),
    "discord": re.compile(r"discord\.(?:gg|com)/", re.I),
    "youtube": re.compile(r"youtube\.com/(?:@|c/|channel/)([A-Za-z0-9_-]+)", re.I),
    "github": re.compile(r"github\.com/([A-Za-z0-9_-]+)", re.I),
    "facebook": re.compile(r"facebook\.com/([A-Za-z0-9_.]+)", re.I),
    "linkedin-şirket": re.compile(r"linkedin\.com/company/", re.I),
}
DIZINLER = {
    "doktortakvimi": "doktortakvimi.com",
    "doktorsitesi": "doktorsitesi.com",
    "clinisyn": "clinisyn.com",
    "terapimap": "terapimap.com",
    "avukat": "avukat.com.tr",
    "yok-akademik": "akademik.yok.gov.tr",
    "yok-atlas": "yokatlas.yok.gov.tr",
    "dergipark": "dergipark.org.tr",
    "tobb": "tobb.org.tr",
    "ticaret-sicil": "ticaretsicil.gov.tr",
    "açık-kapı": "acikkapi.gov.tr",
    "kpss": "osym.gov.tr",
    "e-devlet": "turkiye.gov.tr",
}
HABER = ["hurriyet.com.tr", "milliyet.com.tr", "sabah.com.tr", "sozcu.com.tr",
         "cumhuriyet.com.tr", "ntv.com.tr", "bianet.org", "diken.com.tr",
         "medyascope.tv", "bbc.com/turkce", "dw.com/tr", "euronews.com",
         "cukurovagazetesi.com", "adana5ocak.com", "yenisafak.com", "aa.com.tr"]


def siniflandir(url: str, title: str, desc: str, mod: str) -> Bulgu:
    u = url.lower()
    if LINKEDIN_IN.search(u):
        return Bulgu("linkedin", title, url, desc, etiketler=["profil"])
    for ad, rx in SOSYAL.items():
        if rx.search(u):
            return Bulgu(ad, title, url, desc, etiketler=["sosyal"])
    for ad, dom in DIZINLER.items():
        if dom in u:
            return Bulgu(f"dizin:{ad}", title, url, desc, etiketler=["dizin"])
    for h in HABER:
        if h in u:
            return Bulgu("haber", title, url, desc, etiketler=["haber"])
    return Bulgu("web", title, url, desc, etiketler=[mod])


# ---------------------------------------------------------------- sosyal doğrulama
IG_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def ig_profil(kullanici: str) -> dict | None:
    """Instagram public profil meta'sını çeker (og:description → takipçi/takip/gönderi)."""
    url = f"https://www.instagram.com/{kullanici.strip('/@')}/"
    try:
        r = requests.get(url, headers={"User-Agent": IG_UA, "Accept-Language": "tr-TR,tr;q=0.9"},
                         timeout=TIMEOUT)
    except Exception:
        return None
    if not r.ok:
        return None
    t = r.text

    def meta(prop: str) -> str:
        m = re.search(rf'<meta[^>]+property="{re.escape(prop)}"[^>]+content="([^"]*)"', t)
        return m.group(1) if m else ""

    desc = meta("og:description")
    title = meta("og:title")
    if not desc and not title:
        return None
    sayi = re.findall(r"([\d.,]+[KMB]?)\s*(?:Takipçi|Followers)", desc)
    takip = re.findall(r"([\d.,]+[KMB]?)\s*(?:Takip|Following)", desc)
    gonderi = re.findall(r"([\d.,]+[KMB]?)\s*(?:Gönderi|Posts)", desc)
    return {"kullanici": kullanici, "url": url, "baslik": title, "aciklama": desc,
            "takipci": sayi[0] if sayi else "", "takip": takip[0] if takip else "",
            "gonderi": gonderi[0] if gonderi else ""}


def fb_profil(kullanici: str) -> dict | None:
    url = f"https://www.facebook.com/{kullanici.strip('/@')}"
    try:
        r = requests.get(url, headers={"User-Agent": IG_UA, "Accept-Language": "tr-TR,tr;q=0.9"},
                         timeout=TIMEOUT)
    except Exception:
        return None
    if not r.ok:
        return None
    m = re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"', r.text)
    ti = re.search(r"<title>([^<]*)</title>", r.text)
    if not m and not ti:
        return None
    return {"kullanici": kullanici, "url": url,
            "baslik": ti.group(1).strip() if ti else "",
            "aciklama": m.group(1) if m else ""}


def sosyal_dogrula(r: Rapor, max_profil: int = 8) -> None:
    """Bulgulardaki sosyal medya kullanıcı adlarını gerçekten açıp doğrular."""
    adaylar: list[tuple[str, str]] = []
    for b in r.bulgular:
        if b.kaynak == "instagram":
            m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", b.url)
            if m and m.group(1).lower() not in ("p", "reel", "explore"):
                adaylar.append(("instagram", m.group(1)))
        elif b.kaynak == "facebook":
            m = re.search(r"facebook\.com/([A-Za-z0-9_.]+)", b.url)
            if m and m.group(1).lower() not in ("public", "pages", "profile.php"):
                adaylar.append(("facebook", m.group(1)))

    gorulen = set()
    for tur, k in adaylar:
        if (tur, k.lower()) in gorulen:
            continue
        gorulen.add((tur, k.lower()))
        if len(gorulen) > max_profil:
            break
        if tur == "instagram":
            p = ig_profil(k)
            if p:
                b = Bulgu("instagram-doğrulandı", p["baslik"] or f"@{k}", p["url"],
                          f'{p["takipci"]} takipçi · {p["takip"]} takip · {p["gonderi"]} gönderi'
                          + (f' | {p["aciklama"][:120]}' if p["aciklama"] else ""),
                          guven="yüksek", skor=8, etiketler=["sosyal", "doğrulandı"])
                r.bulgular.append(b)
        else:
            p = fb_profil(k)
            if p:
                b = Bulgu("facebook-doğrulandı", p["baslik"] or k, p["url"],
                          (p["aciklama"] or "")[:160],
                          guven="orta", skor=5, etiketler=["sosyal", "doğrulandı"])
                r.bulgular.append(b)
        time.sleep(1.0)


# ---------------------------------------------------------------- kişi arama
def kisi_ara(isim: str, sehir: str | None = None, sirket: str | None = None,
             derin: bool = False, sosyal: bool = True) -> Rapor:
    r = Rapor(sorgu=isim, tur="kisi")
    r.varyantlar = name_variants(isim)
    if len(r.varyantlar) > 1:
        r.uyarilar.append(
            "Yazım varyantları denendi: " + ", ".join(r.varyantlar[:6])
            + " — bunların AYNI kişi olduğu kesin değil.")

    q_isim = f'"{isim}"'
    sorgular: list[tuple[str, str]] = [(q_isim, "genel")]
    if sehir:
        sorgular += [(f'{q_isim} "{sehir}"', "şehir"), (f"{q_isim} {sehir}", "şehir-geniş")]
    if sirket:
        sorgular.append((f'{q_isim} "{sirket}"', "şirket"))
    sorgular += [
        (f'site:linkedin.com/in "{isim}"', "linkedin"),
        (f'site:instagram.com "{isim}"', "instagram"),
        (f'site:x.com "{isim}"', "x"),
        (f'site:tiktok.com "{isim}"', "tiktok"),
        (f'site:t.me "{isim}"', "telegram"),
        (f'"{isim}" discord', "discord"),
    ]
    if derin:
        for ad, dom in DIZINLER.items():
            sorgular.append((f'site:{dom} "{isim}"', ad))
        for h in HABER[:6]:
            sorgular.append((f'site:{h} "{isim}"', "haber"))
    if sehir or sirket:
        for v in r.varyantlar[1:4]:
            ctx = sehir or sirket
            sorgular.append((f'"{v}" "{ctx}"', "varyant"))

    gorulen: set[str] = set()
    for q, mod in sorgular:
        for hit in ara(q, limit=8):
            url = hit["url"]
            if not url.startswith("http"):
                continue
            key = url.split("?")[0].rstrip("/")
            if key in gorulen:
                continue
            gorulen.add(key)

            metin = f'{hit.get("title","")} {hit.get("desc","")} {url}'
            if not any(fold(v) in fold(metin) for v in [isim] + r.varyantlar):
                continue

            b = siniflandir(url, hit.get("title", ""), hit.get("desc", ""), mod)
            skor = 0
            # bağlam eşleşmesi verilmişse o belirleyici olur
            ctx_verildi = bool(sehir or sirket)
            ctx_eslesti = False
            if sehir and fold(sehir) in fold(metin):
                skor += 5
                ctx_eslesti = True
            if sirket and fold(sirket) in fold(metin):
                skor += 5
                ctx_eslesti = True
            if mod in ("linkedin", "instagram", "x", "tiktok", "telegram", "haber"):
                skor += 2
            if mod in DIZINLER:
                skor += 2
            if fold(isim) in fold(b.baslik):
                skor += 2
            if ctx_verildi and not ctx_eslesti:
                skor -= 4  # bağlam istendi ama tutmadı → bu başka bir kişi olabilir
            b.skor = skor
            b.guven = "yüksek" if skor >= 7 else ("orta" if skor >= 3 else "düşük")
            r.bulgular.append(b)

    if r.bulgular and sosyal:
        sosyal_dogrula(r)

    if not sehir and not sirket:
        r.uyarilar.append("Şehir/şirket verilmedi: aynı isimli FARKLI kişiler karışabilir. "
                          "--sehir veya --sirket ile daralt.")
    if not r.bulgular:
        r.uyarilar.append("Hiç sonuç bulunamadı. İsim yazımını veya kişinin gerçekliğini kontrol et.")
    return r


# ---------------------------------------------------------------- domain arama
def domain_ara(domain: str) -> Rapor:
    r = Rapor(sorgu=domain, tur="domain")
    r.uyarilar.append("crt.sh sorgusu pasiftir; hedefe doğrudan istek gitmez.")

    # SSRF koruması: `domain` doğrulanmadan URL'ye girerse iç ağa istek atılır
    # (127.0.0.1, 192.168.x.x, link-local, localhost). Yalnızca gerçek alan adı.
    domain = (domain or "").strip().lower()
    import re as _re
    if not _re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+", domain):
        r.uyarilar.append(f"Geçersiz alan adı: {domain!r}")
        return r
    # IP literal, localhost, .local, .internal reddedilir
    if _re.fullmatch(r"[\d.]+", domain) or domain.split(".")[-1] in (
            "local", "internal", "localhost", "test", "invalid", "lan", "home"):
        r.uyarilar.append("İç ağ / yerel adres reddedildi (SSRF koruması).")
        return r

    try:
        resp = requests.get(f"https://crt.sh/?q=%25.{domain}&output=json", timeout=TIMEOUT)
        if resp.ok:
            subs = set()
            for row in resp.json():
                for n in (row.get("name_value") or "").split("\n"):
                    n = n.strip().lower().lstrip("*.")
                    if n.endswith(domain):
                        subs.add(n)
            for s in sorted(subs)[:80]:
                r.bulgular.append(Bulgu("crt.sh", s, f"https://{s}/", "sertifika kaydı",
                                        guven="yüksek", skor=5, etiketler=["subdomain"]))
    except Exception as e:
        r.uyarilar.append(f"crt.sh okunamadı: {e}")

    try:
        resp = requests.get(f"https://{domain}/", timeout=TIMEOUT,
                            headers={"User-Agent": "Mozilla/5.0"})
        if resp.ok:
            t = resp.text
            for m in sorted(set(re.findall(r"[A-Za-z0-9._%+-]+@" + re.escape(domain), t))):
                r.bulgular.append(Bulgu("site", m, f"https://{domain}/", "sayfada açık e-posta",
                                        guven="yüksek", skor=5, etiketler=["eposta"]))
            fp = " ".join(x for x in (resp.headers.get("server", ""),
                                      resp.headers.get("x-powered-by", "")) if x)
            if fp.strip():
                r.bulgular.append(Bulgu("header", fp.strip(), f"https://{domain}/",
                                        "sunucu parmak izi", guven="yüksek", skor=3,
                                        etiketler=["teknoloji"]))
            hdr = {h.lower() for h in resp.headers}
            for k in ("strict-transport-security", "content-security-policy",
                      "x-frame-options", "x-content-type-options", "permissions-policy"):
                yok = k not in hdr
                r.bulgular.append(Bulgu("header", f"{k}: {'YOK' if yok else 'var'}",
                                        f"https://{domain}/", "güvenlik başlığı",
                                        guven="yüksek", skor=2 if yok else 1,
                                        etiketler=["başlık"]))
    except Exception as e:
        r.uyarilar.append(f"site okunamadı: {e}")
    return r


# ---------------------------------------------------------------- e-posta arama
def eposta_ara(eposta: str) -> Rapor:
    r = Rapor(sorgu=eposta, tur="eposta")
    for hit in ara(f'"{eposta}"', limit=10):
        b = siniflandir(hit["url"], hit.get("title", ""), hit.get("desc", ""), "genel")
        b.skor = 3
        r.bulgular.append(b)
    dom = eposta.split("@")[-1]
    try:
        resp = requests.get(f"https://{dom}/.well-known/security.txt", timeout=TIMEOUT)
        if resp.ok:
            r.bulgular.append(Bulgu("security.txt", f"{dom} security.txt",
                                    f"https://{dom}/.well-known/security.txt",
                                    "sorumlu açıklama kanalı var", guven="yüksek", skor=4))
    except Exception:
        pass
    if not r.bulgular:
        r.uyarilar.append("E-posta hiçbir açık kaynakta geçmiyor (sızıntı taraması YAPILMADI).")
    return r


# ---------------------------------------------------------------- çıktı
def yaz_konsol(r: Rapor) -> None:
    print(f"\n{'=' * 70}\n  {r.tur.upper()}: {r.sorgu}\n{'=' * 70}")
    if r.varyantlar:
        print("  Varyantlar: " + ", ".join(r.varyantlar[:8]))
    if r.uyarilar:
        print("\n  ⚠ UYARILAR")
        for u in r.uyarilar:
            print(f"    - {u}")
    if not r.bulgular:
        print("\n  SONUÇ YOK.")
        print("\n  Bu da bir bilgi: kişi bu isimle açık kaynakta kayıtlı değil.")
        return

    r.bulgular.sort(key=lambda b: (-b.skor, b.kaynak))
    gruplar: dict[str, list[Bulgu]] = {}
    for b in r.bulgular:
        gruplar.setdefault(b.kaynak, []).append(b)
    for kaynak, items in gruplar.items():
        print(f"\n  [{kaynak.upper()}]  {len(items)} sonuç")
        for b in items:
            y = {"yüksek": "★★★", "orta": "★★", "düşük": "★"}[b.guven]
            print(f"    {y} {b.baslik[:80]}")
            print(f"        {b.url[:115]}")
            if b.aciklama:
                print(f"        {b.aciklama[:160]}")
    print(f"\n  Toplam {len(r.bulgular)} bulgu.")
    print("  NOT: Aynı isim = aynı kişi DEĞİL. ★★★ = bağlam eşleşmesi yüksek.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Açık kaynak kişi/domain/e-posta araştırma")
    sub = ap.add_subparsers(dest="cmd", required=True)

    k = sub.add_parser("kisi", help="kişi ara")
    k.add_argument("isim")
    k.add_argument("--sehir", default=None)
    k.add_argument("--sirket", default=None)
    k.add_argument("--derin", action="store_true")
    k.add_argument("--sosyal-yok", dest="sosyal", action="store_false",
                   help="Instagram/Facebook profil doğrulamasını atla (daha hızlı)")
    k.add_argument("--json", action="store_true")

    d = sub.add_parser("domain", help="domain ara")
    d.add_argument("domain")
    d.add_argument("--json", action="store_true")

    e = sub.add_parser("eposta", help="e-posta ara")
    e.add_argument("eposta")
    e.add_argument("--json", action="store_true")

    a = ap.parse_args()
    if a.cmd == "kisi":
        rapor = kisi_ara(a.isim, a.sehir, a.sirket, a.derin, a.sosyal)
    elif a.cmd == "domain":
        rapor = domain_ara(a.domain)
    else:
        rapor = eposta_ara(a.eposta)

    if getattr(a, "json", False):
        print(json.dumps(asdict(rapor), ensure_ascii=False, indent=2))
    else:
        yaz_konsol(rapor)
    return 0


if __name__ == "__main__":
    sys.exit(main())
