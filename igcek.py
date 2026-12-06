#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
igcek.py — Instagram public profil çekici (tarayıcı köprüsü).

Instagram, düz HTTP isteklerine JS kabuğu döndürüyor (og: meta yok) ve
/api/v1/users/web_profile_info 429 veriyor. Gerçek Chromium ile açıldığında
profil metni DOM'da okunabiliyor ve og:description dolu geliyor.

Kullanım (Hermes browser_exec içinden):
    from tools_ig import ig_cek
    ig_cek(["selenaydgms", "sselenaydogmus"])

Komut satırından tek başına çalışmaz — browser_exec içinde eval edilir.
"""

JS_META = """(() => {
  const g = s => { const e = document.querySelector(s); return e ? e.getAttribute('content') : null; };
  const txt = document.body ? document.body.innerText : '';
  return {
    title: document.title || '',
    desc: g('meta[property="og:description"]') || g('meta[name="description"]') || '',
    body: txt.slice(0, 1200)
  };
})()"""


def _temizle(s: str) -> str:
    return " ".join((s or "").split())


def ig_ayristir(kullanici: str, meta: dict) -> dict:
    """og:description + gövde metninden yapılandırılmış profil çıkar."""
    import re
    desc = _temizle(meta.get("desc", ""))
    body = meta.get("body", "") or ""

    out = {
        "kullanici": kullanici,
        "url": f"https://www.instagram.com/{kullanici.strip('/@')}/",
        "ad": "",
        "takipci": "",
        "takip": "",
        "gonderi": "",
        "bio": "",
        "gizli": "gizli" in body.lower() or "private" in body.lower(),
    }

    m = re.search(r"([\d.,]+[KMB]?)\s*(?:Takipçi|Followers)", desc)
    if m:
        out["takipci"] = m.group(1)
    # "Takip" regex'i "Takipçi" ile çakışır → önce Takipçi'yi maskele
    desc_m = re.sub(r"[\d.,]+[KMB]?\s*(?:Takipçi|Followers)", " ", desc)
    m = re.search(r"([\d.,]+[KMB]?)\s*(?:Takip|Following)", desc_m)
    if m:
        out["takip"] = m.group(1)
    m = re.search(r"([\d.,]+[KMB]?)\s*(?:Gönderi|Posts)", desc)
    if m:
        out["gonderi"] = m.group(1)

    # ad: og:title → "Selen Aydoğmuş (@selenaydgms) • Instagram ..."
    t = _temizle(meta.get("title", ""))
    m = re.search(r"^(.*?)\s*\(@" + re.escape(kullanici) + r"\)", t)
    if m:
        out["ad"] = m.group(1).strip(" •🐴")
    if not out["ad"]:
        out["ad"] = t.split("(@")[0].strip(" •")

    # bio: gövde metninde kullanıcı adından sonra gelen satırlar
    lines = [l.strip() for l in body.split("\n") if l.strip()]
    try:
        i = next(i for i, l in enumerate(lines) if l.lower() == kullanici.lower())
        bio_lines = []
        for l in lines[i + 1:]:
            if l.lower().startswith(kullanici.lower()):
                break
            if "takipçi" in l.lower() or "follower" in l.lower():
                continue
            if l.lower() in ("takip", "follow", "following"):
                continue
            if re.fullmatch(r"[\d.,]+[KMB]?", l):
                continue
            if "gönderisini göster" in l.lower() or "see more" in l.lower():
                break
            bio_lines.append(l)
            if len(bio_lines) >= 4:
                break
        out["bio"] = " · ".join(bio_lines)
    except StopIteration:
        pass
    return out


def ig_cek(kullanicilar, oturum_gecikme=1.5, _goto=None, _wait=None, _js=None):
    """Her profili açıp meta okur.

    Tarayıcı yardımcıları (_goto/_wait/_js) dışarıdan enjekte edilir;
    browser_exec bunları otomatik import etmez.
    """
    import time
    import json
    if _goto is None:
        raise RuntimeError("ig_cek tarayıcı bağlamı gerektirir: "
                           "_goto/_wait/_js enjekte edilmeli (bkz. calistir.py)")
    sonuc = []
    for k in kullanicilar:
        # Kullanıcı adı doğrulanmadan URL'ye gömülürse "a/../../x" gibi
        # değerler Instagram dışına yönlendirebilir; beyaz listeden geçir.
        try:
            from guvenlik import guvenli_kullanici
            k = guvenli_kullanici(k)
        except Exception:
            k = k.strip("/@")
        if not k:
            continue
        try:
            _goto(f"https://www.instagram.com/{k.strip('/@')}/")
            if _wait:
                _wait()
            time.sleep(oturum_gecikme)
            meta = _js(JS_META)
            p = ig_ayristir(k, meta or {})
            sonuc.append(p)
        except Exception as e:
            sonuc.append({"kullanici": k, "hata": str(e)[:120]})
    return sonuc


if __name__ == "__main__":
    print("Bu modül browser_exec içinde kullanılır. Doğrudan çalıştırma.")
