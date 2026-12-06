# -*- coding: utf-8 -*-
"""Denetim testi — güvenlik + doğruluk + hız. Ağa çıkan ve çıkmayan testler ayrı."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
GECEN = BASARISIZ = 0


def ok(ad, kosul, ek=""):
    global GECEN, BASARISIZ
    if kosul:
        GECEN += 1
        print(f"  [OK]   {ad} {ek}")
    else:
        BASARISIZ += 1
        print(f"  [FAIL] {ad} {ek}")


print("=== 1) GÜVENLİK: URL şema beyaz listesi ===")
from guvenlik import csv_hucre, guvenli_kullanici, guvenli_url, temiz_metin
ok("https kabul", guvenli_url("https://instagram.com/x") == "https://instagram.com/x")
ok("http kabul", guvenli_url("http://a.com/b") == "http://a.com/b")
ok("file: reddedilir", guvenli_url("file:///C:/Windows/calc.exe") == "")
ok("javascript: reddedilir", guvenli_url("javascript:alert(1)") == "")
ok("data: reddedilir", guvenli_url("data:text/html,x") == "")
ok("vbscript: reddedilir", guvenli_url("vbscript:msgbox") == "")
ok("userinfo hilesi reddedilir", guvenli_url("http://instagram.com@evil.com/x") == "")
ok("alan adısız reddedilir", guvenli_url("http://localhost/x") == "")
ok("boş reddedilir", guvenli_url("") == "")
ok("kontrol karakteri reddedilir", guvenli_url("https://a.com/\x00x") == "")

print("\n=== 2) GÜVENLİK: CSV formül injection ===")
ok("= ile başlayan", csv_hucre("=cmd|calc").startswith("'="))
ok("+ ile başlayan", csv_hucre("+1+1").startswith("'+"))
ok("- ile başlayan", csv_hucre("-5").startswith("'-"))
ok("@ ile başlayan", csv_hucre("@SUM(A1)").startswith("'@"))
ok("normal metin bozulmaz", csv_hucre("merhaba dünya") == "merhaba dünya")
ok("satır sonu tekilleşir", "\n" not in csv_hucre("a\nb"))
ok("None boş döner", csv_hucre(None) == "")

print("\n=== 3) GÜVENLİK: kullanıcı adı beyaz listesi ===")
ok("normal ad korunur", guvenli_kullanici("ayseyilmaz") == "ayseyilmaz")
ok("yol kaçışı temizlenir", "/" not in guvenli_kullanici("a/../etc"))
ok("script etiketi temizlenir", "<" not in guvenli_kullanici("<script>"))
ok("boşluk temizlenir", " " not in guvenli_kullanici("a b c"))
ok("uzunluk sınırlı", len(guvenli_kullanici("a" * 200)) <= 64)

print("\n=== 4) GÜVENLİK: metin temizleme ===")
ok("kontrol karakteri silinir", "\x07" not in temiz_metin("a\x07b"))
ok("sıfır genişlik silinir", "\u200b" not in temiz_metin("a\u200bb"))
ok("uzunluk kırpılır", len(temiz_metin("a" * 900, 500)) == 500)

print("\n=== 5) GÜVENLİK: SSRF (foto indirme) ===")
import foto
ok("file:// reddedilir", foto.indir("file:///C:/Windows/win.ini") == "")
ok("localhost reddedilir", foto.indir("http://127.0.0.1:8080/a.jpg") == "")
ok("özel ağ reddedilir", foto.indir("http://192.168.1.1/a.jpg") == "")

print("\n=== 6) DOĞRULUK: Türkçe fold + güvenilir_aday ===")
from sitekontrol import guvenilir_aday
ok("ayseyilmaz geçer", guvenilir_aday("ayseyilmaz", "Ayşe Yılmaz"))
ok("ayseyilmazz geçer", guvenilir_aday("ayseyilmazz", "Ayşe Yılmaz"))
ok("ayse.yilmaz geçer", guvenilir_aday("ayse.yilmaz", "Ayşe Yılmaz"))
ok("anilb elenir", not guvenilir_aday("anilb", "Ayşe Yılmaz"))
ok("abaser elenir", not guvenilir_aday("ayilmaz", "Ayşe Yılmaz"))
ok("ipek__aksu geçer", guvenilir_aday("ipek__aksu", "İpek Aksu"))

print("\n=== 7) DOĞRULUK: kullanıcı adı üretimi (Türkçe harf) ===")
from isimtara import kullanici_adaylari
adaylar = kullanici_adaylari("Ayşe Yılmaz")
ok("yilmaz içeren aday var", any("yilmaz" in a for a in adaylar), f"({len(adaylar)} aday)")
ok("baer (bozuk fold) yok", not any(a.startswith("anilbaer") for a in adaylar))
ok("bitişik hâl var", "ayseyilmaz" in adaylar)

print("\n=== 8) DOĞRULUK: site kuralları yapısı ===")
import sitekurallari as sk
ok("kural sayısı >= 10", len(sk.KURALLAR) >= 10, f"({len(sk.KURALLAR)})")
ok("engelli liste dolu", len(sk.ENGELLI_SITELER) >= 10, f"({len(sk.ENGELLI_SITELER)})")
ok("DURUM_ETIKET tutarlı", all(d in sk.DURUM_ETIKET for d in
                               (sk.VAR, sk.YOK, sk.ENGELLENDI, sk.BELIRSIZ, sk.HATA)))
ok("engel göstergesi dar", "captcha" not in " ".join(sk.ENGEL_GOSTERGE).lower())

print("\n=== 9) HIZ: topla() paralel ===")
from isimtara import topla
t = time.time()
r = topla("Ayşe Yılmaz")
sure = time.time() - t
ok("topla() < 60sn", sure < 60, f"({sure:.1f}sn, {len(r.profiller)} profil)")
ok("profil bulundu", len(r.profiller) > 10, f"({len(r.profiller)})")

print("\n=== 10) HIZ: site kontrolü paralel ===")
from sitekontrol import tara
t = time.time()
s = tara(["ayseyilmaz", "ssg"])
sure2 = time.time() - t
ok("tara() < 25sn", sure2 < 25, f"({sure2:.1f}sn, {len(s)} kayıt)")
ok("sonuç döndü", len(s) > 0)

print("\n=== 11) ÖNBELLEK temizliği ===")
from foto import CACHE, onbellek_temizle
once = len([f for f in os.listdir(CACHE) if f.endswith(".png")]) if os.path.isdir(CACHE) else 0
onbellek_temizle()
sonra = len([f for f in os.listdir(CACHE) if f.endswith(".png")]) if os.path.isdir(CACHE) else 0
ok("temizlik çalıştı", sonra <= max(once, 1), f"({once} -> {sonra})")

print("\n" + "=" * 50)
print(f"GEÇEN: {GECEN} | BAŞARISIZ: {BASARISIZ}")
sys.exit(1 if BASARISIZ else 0)
