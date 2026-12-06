# -*- coding: utf-8 -*-
"""Güvenlik yardımcıları — dışarıdan gelen VERİYİ zararsızlaştırır.

Tehdit modeli: arama motoru snippet'leri, profil sayfası HTML'i ve URL'ler
GÜVENİLMEZ. Bir saldırgan kendi profiline `=cmd|...` bio'su ya da
`javascript:` / `file:` semalı bir URL koyabilir; tarayıcıda açılınca veya
CSV Excel'de açılınca kod çalışabilir.

Bu modül TEK yerde toplanmış üç koruma:
  1. guvenli_url()   — sadece http/https, kullanıcı adı kısmı beyaz liste
  2. csv_hucre()     — Excel formül injection ('= + - @' ile başlayan hücre)
  3. temiz_metin()   — kontrol karakteri / sıfır genişlik / aşırı uzunluk
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

# Excel/LibreOffice/Google Sheets bir hücre '=' '+' '-' '@' ile başlarsa
# formül olarak yorumlar. \t ve \r da tetikleyici olabilir (CVE-2014-3524 ailesi).
_FORMUL_BASLANGIC = ("=", "+", "-", "@", "\t", "\r")

# Kontrol karakterleri (satır sonu/satır başı hariç) + sıfır genişlikliler
_KONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060\ufeff]")

# İzin verilen dış URL semaları — file:, javascript:, data:, vbscript: ELENİR
_IYI_SEMA = ("http", "https")


def guvenli_url(url: str) -> str:
    """URL'yi doğrula; güvenli değilse '' döner.

    `webbrowser.open()` Windows'ta `file:///...exe` ile yerel program başlatır ve
    `javascript:` semasını tarayıcıya geçirir. Bu yüzden şema beyaz listesi şart.
    """
    if not url or not isinstance(url, str):
        return ""
    u = url.strip()
    if any(ord(c) < 32 for c in u):        # gizli kontrol karakteri → reddet
        return ""
    try:
        p = urlparse(u)
    except Exception:
        return ""
    if p.scheme.lower() not in _IYI_SEMA:
        return ""
    if not p.netloc or "." not in p.netloc:
        return ""
    # netloc içinde kullanıcı adı hilesi: http://instagram.com@evil.com
    if "@" in p.netloc:
        return ""
    return u


def csv_hucre(deger) -> str:
    """CSV hücresini Excel formül injection'a karşı nötrle.

    Başında '=', '+', '-', '@' varsa tek tırnak eklenir ('=... → '=...).
    Excel bunu düz metin olarak gösterir, formül çalıştırmaz.
    """
    if deger is None:
        return ""
    s = str(deger)
    s = _KONTROL.sub("", s)
    if s and s[0] in _FORMUL_BASLANGIC:
        return "'" + s
    # çok satırlı hücre CSV'yi bozar — tek satıra indir
    return s.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")


def temiz_metin(metin, en_fazla: int = 500) -> str:
    """Görüntülenecek metni temizle: kontrol karakteri, sıfır genişlik, aşırı uzunluk."""
    if metin is None:
        return ""
    s = _KONTROL.sub("", str(metin))
    s = s.replace("\r\n", " ").replace("\n", " ").replace("\t", " ")
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s[:en_fazla]


def guvenli_kullanici(kullanici: str) -> str:
    """Kullanıcı adı beyaz listesi — URL'ye/komuta gömülmeden önce.

    Instagram/TikTok: harf, rakam, nokta, alt çizgi.
    Ekşi/DonanımHaber gibi Türkçe siteler: Türkçe harf de olabilir.
    """
    if not kullanici:
        return ""
    k = str(kullanici).strip().strip("/")
    k = _KONTROL.sub("", k)
    # yol kaçışı ve gömülü sema denemelerini kes
    k = re.sub(r"[^A-Za-z0-9._\-ğüşıöçĞÜŞİÖÇ]", "", k)
    return k[:64]
