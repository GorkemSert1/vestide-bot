import os
import re
import time
import requests
from playwright.sync_api import sync_playwright

TARGET_URL = "https://rooms.vestide.nl/en/find-room/"
AUTH_FILE = "vestide_auth.json"
SEEN_FILE = "gorulen_ilanlar.txt"

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
VESTIDE_EMAIL = os.environ.get("VESTIDE_EMAIL", "")
VESTIDE_PASSWORD = os.environ.get("VESTIDE_PASSWORD", "")

def telegram_bildir(mesaj):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": mesaj}, timeout=10)
    except Exception as e:
        print(f"Telegram hatası: {e}")

def gorulenleri_yukle():
    if not os.path.exists(SEEN_FILE):
        open(SEEN_FILE, "a", encoding="utf-8").close()
        return set()
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def gorulen_kaydet(ilan_url):
    with open(SEEN_FILE, "a", encoding="utf-8") as f:
        f.write(ilan_url + "\n")

def sifre_ekranini_gec(page):
    sifre_kutusu = page.locator("input[type='password']").first
    if sifre_kutusu.is_visible() and VESTIDE_PASSWORD:
        print("İkinci şifre doğrulama ekranı algılandı, otomatik dolduruluyor...")
        eposta_kutusu = page.locator("input[type='email'], input[name*='email' i], input[name*='user' i], input[type='text']").first
        if eposta_kutusu.is_visible() and VESTIDE_EMAIL:
            if not eposta_kutusu.input_value().strip():
                eposta_kutusu.fill(VESTIDE_EMAIL)
        sifre_kutusu.fill(VESTIDE_PASSWORD)

        giris_btn = page.locator("button[type='submit'], input[type='submit']").first
        if giris_btn.is_visible():
            giris_btn.click()
        else:
            sifre_kutusu.press("Enter")

        page.wait_for_load_state("networkidle", timeout=30000)
        time.sleep(3)
        return True
    return False

def basvuru_tikla_veya_git(page, ilan_url):
    apply_link = page.locator("a[href*='apply-for-accommodation']").first
    if apply_link.is_visible():
        apply_link.click()
        page.wait_for_load_state("networkidle", timeout=30000)
        time.sleep(2)
    else:
        id_match = re.search(r"detailId=(\d+)", ilan_url)
        if id_match:
            page.goto(
                f"https://rooms.vestide.nl/en/find-room/apply-for-accommodation/?vastgoedId={id_match.group(1)}",
                wait_until="networkidle",
                timeout=30000,
            )
            time.sleep(2)

def kontrol_et():
    if not os.path.exists(AUTH_FILE) or os.path.getsize(AUTH_FILE) == 0:
        raise RuntimeError("vestide_auth.json bulunamadı veya boş!")

    gorulen_ilanlar = gorulenleri_yukle()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=AUTH_FILE)
        page = context.new_page()

        try:
            page.goto(TARGET_URL, wait_until="networkidle", timeout=30000)
            time.sleep(2)

            if sifre_ekranini_gec(page):
                page.goto(TARGET_URL, wait_until="networkidle", timeout=30000)
                time.sleep(2)

            close_map = page.get_by_text("CLOSE MAP", exact=False)
            if close_map.is_visible():
                close_map.click()
                time.sleep(1.5)

            ilan_linkleri = page.locator("a[href*='detail-accommodation'], a[href*='/find-room/'], a[href*='/room/']").all()
            bulunan_urller = set()
            for link in ilan_linkleri:
                href = link.get_attribute("href")
                if (
                    href
                    and "apply-for-accommodation" not in href
                    and href.rstrip("/") != "/en/find-room"
                ):
                    tam_url = href if href.startswith("http") else f"https://rooms.vestide.nl{href}"
                    bulunan_urller.add(tam_url)

            print(f"Tarama tamamlandı. Bulunan aktif ilan sayısı: {len(bulunan_urller)}")

            for ilan_url in bulunan_urller:
                if ilan_url not in gorulen_ilanlar:
                    print(f"YENİ İLAN BULUNDU: {ilan_url}")
                    gorulen_ilanlar.add(ilan_url)
                    gorulen_kaydet(ilan_url)

                    ilan_sayfasi = context.new_page()
                    ilan_sayfasi.goto(ilan_url, wait_until="networkidle", timeout=30000)
                    time.sleep(2)

                    basvuru_tikla_veya_git(ilan_sayfasi, ilan_url)

                    # Başvuru sonrası ikinci şifre ekranı çıkarsa şifreyi gir ve dönen sayfada başvuruyu tamamla
                    if sifre_ekranini_gec(ilan_sayfasi):
                        if "THANK YOU FOR YOUR APPLICATION" not in ilan_sayfasi.inner_text("body").upper():
                            basvuru_tikla_veya_git(ilan_sayfasi, ilan_url)

                    govde_metni = ilan_sayfasi.inner_text("body")
                    if "THANK YOU FOR YOUR APPLICATION" in govde_metni.upper():
                        telegram_bildir(f"Vestide yeni ilana OTOMATİK BAŞVURULDU!\n{ilan_url}")
                        print("Başvuru onaylandı.")
                    else:
                        h1_el = ilan_sayfasi.locator("h1, h2").first
                        baslik = h1_el.inner_text().strip() if h1_el.is_visible() else ilan_sayfasi.title()
                        satirlar = [s.strip() for s in govde_metni.splitlines() if s.strip()]
                        ozet = " | ".join(satirlar[:6])[:250]
                        telegram_bildir(
                            f"Başvuru tamamlanamadı!\nİlan: {ilan_url}\nEkran: {baslik}\nDetay: {ozet}"
                        )
                        print(f"Başvuru onaylanmadı. Ekran başlığı: {baslik}")

                    ilan_sayfasi.close()
        finally:
            browser.close()

if __name__ == "__main__":
    kontrol_et()