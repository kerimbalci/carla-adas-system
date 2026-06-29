import pygame
import json
import math
import time
import os
import sys

# --- AYARLAR ---
DATA_FILE_PATH = r'C:\Users\okanb\OneDrive\Masaüstü\bitirme_projesi\veriler.json'
PENCERE_GENISLIK = 1000
PENCERE_YUKSEKLIK = 620
FPS = 20

# --- RENKLER ---
ARKAPLAN       = (10,  10,  18)
PANEL_BG       = (18,  18,  30)
PANEL_KENAR    = (45,  45,  70)

BEYAZ          = (255, 255, 255)
GRI_ACIK       = (180, 180, 200)
GRI_KOYU       = (80,  80,  100)

YESiL          = (34,  197, 94)
YESiL_KOYU     = (22,  130, 60)
SARI           = (245, 180, 0)
SARI_KOYU      = (160, 115, 0)
KIRMIZI        = (226, 75,  74)
KIRMIZI_KOYU   = (140, 35,  35)
MOR            = (99,  102, 241)
MOR_ACIK       = (165, 168, 255)
TURUNCU        = (255, 140, 0)
TURUNCU_KOYU   = (160, 80,  0)
CYAN           = (0,   200, 220)
CYAN_KOYU      = (0,   100, 120)

HIZGOSTER_BG   = (22,  22,  38)
HIZGOSTER_RING = (40,  40,  60)


def renk_karisti(r1, r2, t):
    t = max(0.0, min(1.0, t))
    return (
        int(r1[0] + (r2[0] - r1[0]) * t),
        int(r1[1] + (r2[1] - r1[1]) * t),
        int(r1[2] + (r2[2] - r1[2]) * t),
    )


def yuvarlatilmis_dikdortgen(surface, renk, rect, radius, kenar_rengi=None, kenar_kalinlik=1):
    pygame.draw.rect(surface, renk, rect, border_radius=radius)
    if kenar_rengi:
        pygame.draw.rect(surface, kenar_rengi, rect, kenar_kalinlik, border_radius=radius)


def hiz_ark_ciz(surface, merkez, dis_r, ic_r, hiz, max_hiz=120):
    cx, cy = merkez
    baslangic_aci = 210
    toplam_aci    = 240

    for angle_deg in range(int(baslangic_aci), int(baslangic_aci - toplam_aci) - 1, -1):
        angle_rad = math.radians(angle_deg)
        for r in range(ic_r, dis_r):
            x = cx + int(r * math.cos(angle_rad))
            y = cy - int(r * math.sin(angle_rad))
            if 0 <= x < surface.get_width() and 0 <= y < surface.get_height():
                surface.set_at((x, y), HIZGOSTER_RING)

    oran = min(hiz / max_hiz, 1.0)
    dolu_aci = int(toplam_aci * oran)

    if oran < 0.5:
        ark_renk = renk_karisti(YESiL, SARI, oran * 2)
    else:
        ark_renk = renk_karisti(SARI, KIRMIZI, (oran - 0.5) * 2)

    for angle_deg in range(int(baslangic_aci), int(baslangic_aci - dolu_aci) - 1, -1):
        angle_rad = math.radians(angle_deg)
        for r in range(ic_r, dis_r):
            x = cx + int(r * math.cos(angle_rad))
            y = cy - int(r * math.sin(angle_rad))
            if 0 <= x < surface.get_width() and 0 <= y < surface.get_height():
                surface.set_at((x, y), ark_renk)

    for i in range(0, 13):
        oran_tik = i / 12.0
        aci_tik = math.radians(baslangic_aci - oran_tik * toplam_aci)
        uzun = i % 3 == 0
        r_dis = dis_r + (8 if uzun else 4)
        r_ic  = dis_r + 1
        x1 = cx + int(r_ic  * math.cos(aci_tik))
        y1 = cy - int(r_ic  * math.sin(aci_tik))
        x2 = cx + int(r_dis * math.cos(aci_tik))
        y2 = cy - int(r_dis * math.sin(aci_tik))
        pygame.draw.line(surface, GRI_KOYU, (x1, y1), (x2, y2), 2 if uzun else 1)

    return ark_renk


def mesafe_seviyesi(mesafe):
    if mesafe is None:
        return 'none'
    if mesafe < 15:
        return 'danger'
    if mesafe < 40:
        return 'warning'
    return 'safe'


def isik_seviyesi(mesafe):
    """Trafik ışığı için mesafe seviyesi (daha geniş eşikler)."""
    if mesafe is None:
        return 'none'
    if mesafe < 20:
        return 'danger'
    if mesafe < 50:
        return 'warning'
    return 'safe'


def seviye_rengi(seviye):
    if seviye == 'danger':
        return KIRMIZI
    if seviye == 'warning':
        return SARI
    if seviye == 'safe':
        return YESiL
    return GRI_KOYU


def mesafe_karti_ciz(surface, fontlar, rect, baslik, simge, mesafe, seviye):
    x, y, w, h = rect

    if seviye == 'danger':
        bg = (50, 15, 15); kenar = KIRMIZI_KOYU
    elif seviye == 'warning':
        bg = (45, 35, 5);  kenar = SARI_KOYU
    elif seviye == 'safe':
        bg = (10, 35, 20); kenar = YESiL_KOYU
    else:
        bg = PANEL_BG;     kenar = PANEL_KENAR

    yuvarlatilmis_dikdortgen(surface, bg, (x, y, w, h), 12, kenar, 1)

    etiket_surf = fontlar['kucuk'].render(baslik, True, GRI_ACIK)
    surface.blit(etiket_surf, (x + 14, y + 10))

    simge_surf = fontlar['kucuk'].render(simge, True, seviye_rengi(seviye))
    surface.blit(simge_surf, (x + w - simge_surf.get_width() - 14, y + 10))

    if mesafe is None:
        deger_str = "--"; renk = GRI_KOYU
    else:
        deger_str = f"{mesafe:.1f}m"; renk = seviye_rengi(seviye)

    deger_surf = fontlar['buyuk'].render(deger_str, True, renk)
    surface.blit(deger_surf, (x + 14, y + h // 2 - 6))

    if seviye == 'danger':
        alt = "COK YAKIN!"
    elif seviye == 'warning':
        alt = "Dikkat et"
    elif seviye == 'safe':
        alt = "Guvenli"
    else:
        alt = "Tespit yok"

    alt_surf = fontlar['mikro'].render(alt, True, GRI_KOYU)
    surface.blit(alt_surf, (x + 14, y + h - 20))


def tabela_karti_ciz(surface, fontlar, rect, tabelalar):
    """
    Aktif tabelaları gösterir: stop_sign, turn_right, turn_left.
    """
    x, y, w, h = rect

    tabela_bilgi = {
        'stop_sign':  ('DUR',  KIRMIZI, '[8]'),
        'turn_right': ('SAG',  SARI,    '[>]'),
        'turn_left':  ('SOL',  SARI,    '[<]'),
    }

    aktif = [t for t in tabelalar if t in tabela_bilgi]

    if aktif:
        bg = (40, 30, 5); kenar = SARI_KOYU
    else:
        bg = PANEL_BG;    kenar = PANEL_KENAR

    yuvarlatilmis_dikdortgen(surface, bg, (x, y, w, h), 12, kenar, 1)

    baslik_surf = fontlar['kucuk'].render("Tabelalar", True, GRI_ACIK)
    surface.blit(baslik_surf, (x + 14, y + 10))

    if not aktif:
        bos_surf = fontlar['mikro'].render("Tespit yok", True, GRI_KOYU)
        surface.blit(bos_surf, (x + 14, y + h // 2 - bos_surf.get_height() // 2))
        return

    satirlar = []
    for t in aktif[:3]:  # En fazla 3 tabela göster
        metin, renk, ikon = tabela_bilgi[t]
        satirlar.append((f"{ikon} {metin}", renk))

    satir_y = y + h // 2 - len(satirlar) * 11
    for metin, renk in satirlar:
        s = fontlar['orta'].render(metin, True, renk)
        surface.blit(s, (x + 14, satir_y))
        satir_y += 24


def isik_karti_ciz(surface, fontlar, rect, mesafe, seviye):
    """
    Trafik ışığı mesafe kartı.
    """
    x, y, w, h = rect

    if seviye == 'danger':
        bg = (50, 15, 15); kenar = KIRMIZI_KOYU
    elif seviye == 'warning':
        bg = (40, 35, 5);  kenar = SARI_KOYU
    elif seviye == 'safe':
        bg = (5,  30, 40); kenar = CYAN_KOYU
    else:
        bg = PANEL_BG;     kenar = PANEL_KENAR

    yuvarlatilmis_dikdortgen(surface, bg, (x, y, w, h), 12, kenar, 1)

    baslik_surf = fontlar['kucuk'].render("Trafik Isigi", True, GRI_ACIK)
    surface.blit(baslik_surf, (x + 14, y + 10))

    ikon_renk = CYAN if seviye == 'safe' else seviye_rengi(seviye)
    simge_surf = fontlar['kucuk'].render("[TL]", True, ikon_renk)
    surface.blit(simge_surf, (x + w - simge_surf.get_width() - 14, y + 10))

    if mesafe is None:
        deger_str = "--"; renk = GRI_KOYU
    else:
        deger_str = f"{mesafe:.1f}m"; renk = ikon_renk

    deger_surf = fontlar['buyuk'].render(deger_str, True, renk)
    surface.blit(deger_surf, (x + 14, y + h // 2 - 6))

    if seviye == 'danger':
        alt = "DUR - Isik yakin!"
    elif seviye == 'warning':
        alt = "Yavaslayin"
    elif seviye == 'safe':
        alt = "Isik goruldu"
    else:
        alt = "Tespit yok"

    alt_surf = fontlar['mikro'].render(alt, True, GRI_KOYU)
    surface.blit(alt_surf, (x + 14, y + h - 20))


def uyari_bandi_ciz(surface, fontlar, rect, hiz, arac_seviye, yaya_seviye,
                    isik_seviye, tabelalar):
    """
    Tüm uyarıları birleştirip en kritik olanı gösterir.
    """
    x, y, w, h = rect

    # Öncelik sırası: tehlike > uyarı, tabelalar dahil
    stop_aktif  = 'stop_sign'  in tabelalar
    sag_aktif   = 'turn_right' in tabelalar
    sol_aktif   = 'turn_left'  in tabelalar

    tehlike = (arac_seviye == 'danger' or yaya_seviye == 'danger' or
               isik_seviye == 'danger')
    uyari   = (arac_seviye == 'warning' or yaya_seviye == 'warning' or
               isik_seviye == 'warning' or stop_aktif)

    if tehlike:
        if isik_seviye == 'danger':
            mesaj = "DUR  -  Trafik isigi cok yakin"
            alt   = "Frene basin"
        elif yaya_seviye == 'danger':
            mesaj = "DUR  -  Yaya cok yakin!"
            alt   = "Acil frenleme"
        else:
            mesaj = "HEMEN DUR!  Arac cok yakin"
            alt   = "Acil frenleme gerekiyor"
        bg = (55, 12, 12); kenar = KIRMIZI; ikon_renk = KIRMIZI; ikon = "!"

    elif stop_aktif:
        mesaj = "DUR TABELASI goruldu"
        alt   = "Durmaya hazirlanin"
        bg = (50, 20, 5); kenar = TURUNCU; ikon_renk = TURUNCU; ikon = "8"

    elif sag_aktif and sol_aktif:
        mesaj = "YON TABELASI  -  Saga/Sola don"
        alt   = "Kavsakta dikkatli olun"
        bg = (40, 36, 5); kenar = SARI; ikon_renk = SARI; ikon = ">"

    elif sag_aktif:
        mesaj = "SAGA DON tabelasi"
        alt   = "Saga donmeye hazirlanin"
        bg = (40, 36, 5); kenar = SARI; ikon_renk = SARI; ikon = ">"

    elif sol_aktif:
        mesaj = "SOLA DON tabelasi"
        alt   = "Sola donmeye hazirlanin"
        bg = (40, 36, 5); kenar = SARI; ikon_renk = SARI; ikon = "<"

    elif uyari:
        if isik_seviye == 'warning':
            mesaj = "YAVASLAYIN  -  Trafik isigi yakin"
            alt   = "Durma noktasina hazirlanin"
        elif yaya_seviye == 'warning':
            mesaj = "DIKKAT  -  Yaya yaklasıyor"
            alt   = "Hizinizi azaltin"
        else:
            mesaj = "YAVASLAYIN  -  Ondeki arac yakin"
            alt   = "Mesafeyi koruyun"
        bg = (48, 36, 5); kenar = SARI; ikon_renk = SARI; ikon = "!"

    else:
        mesaj = "Yol acik  -  Guvenli suruc"
        alt   = "Tum sensorler normal"
        bg = (10, 35, 20); kenar = YESiL_KOYU; ikon_renk = YESiL; ikon = "OK"

    yuvarlatilmis_dikdortgen(surface, bg, (x, y, w, h), 12, kenar, 1)

    pygame.draw.circle(surface, ikon_renk, (x + 28, y + h // 2), 14)
    ikon_surf = fontlar['mikro'].render(ikon, True, ARKAPLAN)
    surface.blit(ikon_surf, (x + 28 - ikon_surf.get_width() // 2,
                              y + h // 2 - ikon_surf.get_height() // 2))

    mesaj_surf = fontlar['orta'].render(mesaj, True, BEYAZ)
    surface.blit(mesaj_surf, (x + 52, y + h // 2 - mesaj_surf.get_height() - 2))

    alt_surf = fontlar['kucuk'].render(alt, True, GRI_ACIK)
    surface.blit(alt_surf, (x + 52, y + h // 2 + 4))


def veri_oku(dosya_yolu):
    try:
        with open(dosya_yolu, 'r') as f:
            return json.load(f)
    except Exception:
        return None


def main():
    pygame.init()
    pygame.display.set_caption("ADAS Gösterge Paneli")
    ekran = pygame.display.set_mode((PENCERE_GENISLIK, PENCERE_YUKSEKLIK))
    saat  = pygame.time.Clock()

    fontlar = {
        'baslik' : pygame.font.SysFont('Arial', 11),
        'mikro'  : pygame.font.SysFont('Arial', 12, bold=True),
        'kucuk'  : pygame.font.SysFont('Arial', 13),
        'orta'   : pygame.font.SysFont('Arial', 15, bold=True),
        'buyuk'  : pygame.font.SysFont('Arial', 24, bold=True),
        'dev'    : pygame.font.SysFont('Arial', 52, bold=True),
        'birim'  : pygame.font.SysFont('Arial', 14),
    }

    gosterilen_hiz = 0.0
    son_guncelleme = "--:--:--"
    baglanti_durum = False

    print("ADAS Gösterge başlatıldı.")
    print(f"Veri dosyası: {DATA_FILE_PATH}")
    print("Çıkmak için pencereyi kapatın veya ESC'ye basın.")

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                pygame.quit(); sys.exit()

        # --- VERİ OKU ---
        veri = veri_oku(DATA_FILE_PATH)

        if veri:
            hedef_hiz      = float(veri.get('hiz', 0))
            arac_mesafe    = veri.get('arac_mesafe', None)
            yaya_mesafe    = veri.get('yaya_mesafe', None)
            isik_mesafe    = veri.get('isik_mesafe', None)
            tabelalar      = veri.get('tabelalar', [])
            tespitler      = veri.get('tespitler', [])
            baglanti_durum = True
            now            = time.localtime()
            son_guncelleme = f"{now.tm_hour:02d}:{now.tm_min:02d}:{now.tm_sec:02d}"
        else:
            hedef_hiz   = 0.0
            arac_mesafe = None
            yaya_mesafe = None
            isik_mesafe = None
            tabelalar   = []
            tespitler   = []
            baglanti_durum = False

        gosterilen_hiz += (hedef_hiz - gosterilen_hiz) * 0.25

        arac_seviye = mesafe_seviyesi(arac_mesafe)
        yaya_seviye = mesafe_seviyesi(yaya_mesafe)
        isik_seviye = isik_seviyesi(isik_mesafe)

        # --- ÇİZİM ---
        ekran.fill(ARKAPLAN)

        # ── ÜST BAR ──────────────────────────────────────────────
        yuvarlatilmis_dikdortgen(ekran, PANEL_BG, (10, 10, PENCERE_GENISLIK - 20, 36), 8, PANEL_KENAR)
        baslik_surf = fontlar['baslik'].render("ADAS  —  Gelismis Surucu Destek Sistemi", True, GRI_KOYU)
        ekran.blit(baslik_surf, (24, 21))
        dot_renk = YESiL if baglanti_durum else KIRMIZI
        pygame.draw.circle(ekran, dot_renk, (PENCERE_GENISLIK - 100, 28), 5)
        durum_surf = fontlar['baslik'].render("Canli veri" if baglanti_durum else "Baglanti yok",
                                              True, dot_renk)
        ekran.blit(durum_surf, (PENCERE_GENISLIK - 90, 21))

        # ── HIZ GÖSTERGESİ (Sol panel 310px) ────────────────────
        hiz_panel_rect = (10, 54, 310, 300)
        yuvarlatilmis_dikdortgen(ekran, HIZGOSTER_BG, hiz_panel_rect, 14, PANEL_KENAR)

        hiz_merkez = (165, 205)
        ark_renk = hiz_ark_ciz(ekran, hiz_merkez, 100, 82, gosterilen_hiz)

        hiz_int  = int(round(gosterilen_hiz))
        hiz_surf = fontlar['dev'].render(str(hiz_int), True, ark_renk)
        ekran.blit(hiz_surf, (hiz_merkez[0] - hiz_surf.get_width() // 2,
                               hiz_merkez[1] - hiz_surf.get_height() // 2 - 4))
        birim_surf = fontlar['birim'].render("km/h", True, GRI_KOYU)
        ekran.blit(birim_surf, (hiz_merkez[0] - birim_surf.get_width() // 2,
                                 hiz_merkez[1] + 32))
        hedef_surf = fontlar['kucuk'].render("Hedef: 30 km/h", True, MOR_ACIK)
        ekran.blit(hedef_surf, (hiz_merkez[0] - hedef_surf.get_width() // 2, 312))
        serit_surf = fontlar['kucuk'].render("Serit:  Aktif", True, YESiL)
        ekran.blit(serit_surf, (hiz_merkez[0] - serit_surf.get_width() // 2, 330))

        # ── SAĞ KISIM: 4 kart (2x2 grid) ────────────────────────
        # Kart boyutları: genişlik=320, yükseklik=120, boşluk=10
        kart_w  = 320
        kart_h  = 120
        kart_x1 = 330
        kart_x2 = 660
        kart_y1 = 54
        kart_y2 = 184

        # Kart 1 — Önde araç
        mesafe_karti_ciz(ekran, fontlar,
                         (kart_x1, kart_y1, kart_w, kart_h),
                         "Ondeki Arac", "[>]",
                         arac_mesafe, arac_seviye)

        # Kart 2 — Yaya (DÜZELTME 2)
        mesafe_karti_ciz(ekran, fontlar,
                         (kart_x2, kart_y1, kart_w, kart_h),
                         "Yaya", "[P]",
                         yaya_mesafe, yaya_seviye)

        # Kart 3 — Trafik ışığı (DÜZELTME 3)
        isik_karti_ciz(ekran, fontlar,
                       (kart_x1, kart_y2, kart_w, kart_h),
                       isik_mesafe, isik_seviye)

        # Kart 4 — Tabelalar (DÜZELTME 4)
        tabela_karti_ciz(ekran, fontlar,
                         (kart_x2, kart_y2, kart_w, kart_h),
                         tabelalar)

        # ── UYARI BANDI ──────────────────────────────────────────
        uyari_y = kart_y2 + kart_h + 10
        uyari_bandi_ciz(ekran, fontlar,
                        (330, uyari_y, 650, 60),
                        int(gosterilen_hiz),
                        arac_seviye, yaya_seviye, isik_seviye, tabelalar)

        # ── ALT BİLGİ SATIRLARI ──────────────────────────────────
        bilgi_y = uyari_y + 70
        bilgiler = [
            ("Tespit edilen nesne", f"{len(tespitler)} nesne"),
            ("Son guncelleme",      son_guncelleme),
            ("Veri kaynagi",        "veriler.json"),
        ]
        for i, (anahtar, deger) in enumerate(bilgiler):
            by = bilgi_y + i * 26
            pygame.draw.line(ekran, PANEL_KENAR, (330, by), (985, by), 1)
            a_surf = fontlar['kucuk'].render(anahtar, True, GRI_KOYU)
            d_surf = fontlar['kucuk'].render(deger,   True, GRI_ACIK)
            ekran.blit(a_surf, (340, by + 6))
            ekran.blit(d_surf, (985 - d_surf.get_width(), by + 6))
        pygame.draw.line(ekran, PANEL_KENAR,
                         (330, bilgi_y + len(bilgiler) * 26),
                         (985, bilgi_y + len(bilgiler) * 26), 1)

        # ── ALT HIZ ÇUBUĞU ────────────────────────────────────────
        cubuk_y = bilgi_y + len(bilgiler) * 26 + 6
        alan_kalan = PENCERE_YUKSEKLIK - cubuk_y - 10

        if alan_kalan > 90:
            yuvarlatilmis_dikdortgen(ekran, PANEL_BG,
                                      (10, cubuk_y, PENCERE_GENISLIK - 20, alan_kalan), 14, PANEL_KENAR)

            grafik_baslik = fontlar['kucuk'].render("Hiz Durumu", True, GRI_KOYU)
            ekran.blit(grafik_baslik, (24, cubuk_y + 10))

            cubuk_ic_x = 24
            cubuk_ic_y = cubuk_y + 34
            cubuk_ic_w = PENCERE_GENISLIK - 48
            cubuk_ic_h = 20

            yuvarlatilmis_dikdortgen(ekran, (30, 30, 45),
                                      (cubuk_ic_x, cubuk_ic_y, cubuk_ic_w, cubuk_ic_h), 6)

            dolu_w = int(cubuk_ic_w * min(gosterilen_hiz / 120.0, 1.0))
            if dolu_w > 6:
                yuvarlatilmis_dikdortgen(ekran, ark_renk,
                                          (cubuk_ic_x, cubuk_ic_y, dolu_w, cubuk_ic_h), 6)

            for sinir in [30, 60, 90]:
                sinir_x = cubuk_ic_x + int(cubuk_ic_w * sinir / 120.0)
                pygame.draw.line(ekran, PANEL_KENAR,
                                 (sinir_x, cubuk_ic_y - 4),
                                 (sinir_x, cubuk_ic_y + cubuk_ic_h + 4), 1)
                s_surf = fontlar['mikro'].render(str(sinir), True, GRI_KOYU)
                ekran.blit(s_surf, (sinir_x - s_surf.get_width() // 2, cubuk_ic_y + cubuk_ic_h + 6))

            ekran.blit(fontlar['mikro'].render("0",   True, GRI_KOYU),
                       (cubuk_ic_x, cubuk_ic_y + cubuk_ic_h + 6))
            surf_120 = fontlar['mikro'].render("120", True, GRI_KOYU)
            ekran.blit(surf_120, (cubuk_ic_x + cubuk_ic_w - surf_120.get_width(),
                                   cubuk_ic_y + cubuk_ic_h + 6))

            # Seviye gösterge kartları
            kart_basi = cubuk_ic_y + cubuk_ic_h + 28
            kalan = PENCERE_YUKSEKLIK - kart_basi - 12
            if kalan > 40:
                kucuk_w = (PENCERE_GENISLIK - 48 - 20) // 3
                kucuk_kartlar = [
                    ("Guvenli",  "> 40m",  YESiL),
                    ("Dikkat",   "15-40m", SARI),
                    ("Tehlike",  "< 15m",  KIRMIZI),
                ]
                for idx, (etiket, aralik, renk) in enumerate(kucuk_kartlar):
                    kx = cubuk_ic_x + idx * (kucuk_w + 10)
                    ky = kart_basi
                    kh = min(kalan, 44)
                    yuvarlatilmis_dikdortgen(ekran, PANEL_BG, (kx, ky, kucuk_w, kh), 8, PANEL_KENAR)
                    pygame.draw.circle(ekran, renk, (kx + 14, ky + kh // 2), 5)
                    e_surf = fontlar['kucuk'].render(etiket, True, BEYAZ)
                    a_surf = fontlar['mikro'].render(aralik, True, GRI_KOYU)
                    ekran.blit(e_surf, (kx + 26, ky + kh // 2 - e_surf.get_height() - 1))
                    ekran.blit(a_surf, (kx + 26, ky + kh // 2 + 2))

        pygame.display.flip()
        saat.tick(FPS)


if __name__ == '__main__':
    main()