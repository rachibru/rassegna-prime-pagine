import os
import re
import html
import time
import datetime
import zoneinfo
import urllib.parse
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai
from google.genai import types

HEADER_IMAGE_URL = "https://static.brunorachiele.it/postsettimanali/rassegna_stampa_domenicale_cover.png"
STATIC_PAGE_URL = "https://www.brunorachiele.it/p/prime-pagine-dei-giornali.html"

PERSONAL_AD_HTML = '<div class="br-ad-slot" data-slot="in-article-1"></div>'

RSS_QUOTIDIANI_DOMENICA = [
    {"source": "ANSA", "url": "https://www.ansa.it/sito/notizie/topnews/topnews_rss.xml"},
    {"source": "Corriere della Sera", "url": "https://www.corriere.it/dynamic-feed/rss/section/Politica.xml"},
    {"source": "La Repubblica", "url": "https://www.repubblica.it/rss/homepage/rss2.0.xml"},
    {"source": "Il Sole 24 Ore", "url": "https://www.ilsole24ore.com/rss/italia.xml"},
    {"source": "La Stampa", "url": "https://www.lastampa.it/rss/copertina.xml"},
    {"source": "Il Fatto Quotidiano", "url": "https://www.ilfattoquotidiano.it/feed/"},
    {"source": "Adnkronos", "url": "https://www.adnkronos.com/RSS_PrimaPagina.xml"},
    {"source": "Sky TG24", "url": "https://tg24.sky.it/rss/tg24.xml"},
    {"source": "Il Post", "url": "https://www.ilpost.it/feed/"}
]


def calcola_pasqua(year):
    """Calcola la data della Pasqua gregoriana (algoritmo di Meeus/Jones/Butcher)."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return datetime.date(year, month, day)


def get_saluto_festivita(today):
    """Restituisce il buongiorno personalizzato in base alle festività italiane."""
    festivita_fisse = {
        (1, 1): "Buongiorno e buon anno",
        (1, 6): "Buongiorno e buona Epifania",
        (4, 25): "Buongiorno e buon San Marco",
        (5, 1): "Buongiorno e buon Primo Maggio",
        (6, 2): "Buongiorno e buona Festa della Repubblica",
        (8, 15): "Buongiorno e buon Ferragosto",
        (11, 1): "Buongiorno e buon Ognissanti",
        (12, 8): "Buongiorno e buona Immacolata",
        (12, 24): "Buongiorno e buona vigilia di Natale",
        (12, 25): "Buongiorno e buon Natale",
        (12, 26): "Buongiorno e buon Santo Stefano",
        (12, 31): "Buongiorno e buona vigilia di Capodanno",
    }

    pasqua = calcola_pasqua(today.year)
    pasquetta = pasqua + datetime.timedelta(days=1)

    if today == pasqua:
        return "Buongiorno e buona Pasqua"
    if today == pasquetta:
        return "Buongiorno e buona Pasquetta"

    return festivita_fisse.get((today.month, today.day), "Buongiorno")


def get_blogger_access_token(client_id, client_secret, refresh_token):
    """Ottiene un nuovo Access Token per Blogger via OAuth 2.0."""
    print("Richiesta token di accesso a Google OAuth 2.0...")
    url = "https://oauth2.googleapis.com/token"
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token"
    }
    response = requests.post(url, data=payload, timeout=30)
    if response.status_code != 200:
        raise RuntimeError(f"Errore OAuth Google: {response.status_code} - {response.text}")

    token_data = response.json()
    return token_data.get("access_token")


def sunday_post_already_exists(blog_id, access_token, today_str):
    """Evita duplicati se il workflow viene rilanciato manualmente la domenica."""
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts?labels=Settimana&maxResults=5"
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        r = requests.get(url, headers=headers, timeout=20)
        if r.status_code == 200:
            for item in r.json().get("items", []):
                published = item.get("published", "")
                if today_str in item.get("title", "") or published.startswith(datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Rome")).strftime("%Y-%m-%d")):
                    return item.get("url")
    except Exception as e:
        print(f"[-] Avviso controllo duplicati domenica: {e}")
    return None


def fetch_weekly_news_rss():
    """Recupera le principali notizie della SETTIMANA tramite Google News RSS."""
    print("Estrazione notizie della settimana tramite Google News RSS...")

    topics = {
        "POLITICA ED ELEZIONI": "politica+italia+governo+parlamento+sondaggi+when:7d",
        "ESTERI ED ATTUALITA": "esteri+geopolitica+mondo+attualita+when:7d",
        "ECONOMIA E GIORNALI": "economia+fisco+mercati+lavoro+when:7d"
    }

    news_text = ""
    total_found = 0

    for category, query in topics.items():
        news_text += f"\n--- {category} DELLA SETTIMANA ---\n"
        encoded_query = urllib.parse.quote(query)
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=it&gl=IT&ceid=IT:it"

        try:
            feed = feedparser.parse(rss_url)
            entries = feed.entries[:8]
            for idx, entry in enumerate(entries, 1):
                title = entry.get("title", "")
                source = entry.get("source", {}).get("title", "Testata Giornalistica")
                published = entry.get("published", "")

                if title:
                    news_text += f"{idx}. [{source}] {title} (Pubblicato: {published})\n"
                    total_found += 1
        except Exception as e:
            print(f"[-] Errore nel recupero RSS per {category}: {e}")

    print(f"[+] Totale notizie estratte per la rassegna: {total_found}")
    return news_text


def build_rss_headlines_html():
    """Recupera l'apertura più recente dai 9 feed RSS dei principali quotidiani italiani."""
    print("Estrazione titoli RSS di apertura della domenica mattina...")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    }
    blocks = []

    for feed in RSS_QUOTIDIANI_DOMENICA:
        try:
            r = requests.get(feed["url"], headers=headers, timeout=12)
            if r.status_code != 200:
                continue

            parsed = feedparser.parse(r.content)
            entries = parsed.entries or []

            entries_with_date = [e for e in entries if e.get("published_parsed") or e.get("updated_parsed")]
            if entries_with_date:
                entries = sorted(
                    entries_with_date,
                    key=lambda e: e.get("published_parsed") or e.get("updated_parsed"),
                    reverse=True
                )

            for entry in entries:
                clean_title = BeautifulSoup(entry.get("title", ""), "html.parser").get_text().strip()
                if len(clean_title) <= 15:
                    continue

                raw_summary = entry.get("summary") or entry.get("description") or ""
                clean_summary = " ".join(BeautifulSoup(raw_summary, "html.parser").get_text().split())
                if len(clean_summary) > 145:
                    clean_summary = clean_summary[:142].rsplit(" ", 1)[0] + "..."
                if clean_summary.lower() == clean_title.lower():
                    clean_summary = ""

                safe_source = html.escape(feed["source"])
                safe_title = html.escape(clean_title)
                safe_summary = html.escape(clean_summary)
                summary_html = (
                    f"<p style='margin:6px 0 0; font-size:0.86rem; color:#475569; line-height:1.45;'>{safe_summary}</p>"
                    if safe_summary else ""
                )
                blocks.append(
                    f"<div style='padding:12px 14px; background:#ffffff; border:1px solid #e2e8f0; border-radius:8px;'>"
                    f"<span style='display:inline-block; font-size:0.75rem; font-weight:700; text-transform:uppercase; letter-spacing:0.04em; color:#0b4a9f; margin-bottom:4px;'>{safe_source}</span>"
                    f"<p style='margin:0; font-size:0.98rem; font-weight:600; color:#0f172a; line-height:1.45;'>&laquo;{safe_title}&raquo;</p>"
                    f"{summary_html}"
                    f"</div>"
                )
                break
        except Exception as e:
            print(f"[-] Errore RSS {feed['source']}: {e}")

    if not blocks:
        return ""

    return f"""
  <div style="margin:28px 0 18px; padding:18px; background:#f8fafc; border-left:4px solid #0b4a9f; border-radius:10px;">
    <h2 style="margin:0 0 14px; font-size:1.15rem; color:#0f172a;">I temi principali in apertura stamattina</h2>
    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(260px, 1fr)); gap:12px;">
      {"".join(blocks)}
    </div>
  </div>
"""


def generate_with_retry(gemini_client, prompt, sys_instruction, max_retries=3):
    """Chiamata con retry per la generazione con Gemini API."""
    for attempt in range(1, max_retries + 1):
        try:
            print(f"Tentativo {attempt}/{max_retries}: Generazione rassegna con Gemini...")
            response = gemini_client.models.generate_content(
                model="gemini-3.8-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=sys_instruction,
                    temperature=0.7
                )
            )
            return response.text
        except Exception as e:
            print(f"[-] Errore al tentativo {attempt}: {e}")
            if attempt < max_retries:
                time.sleep(attempt * 5)
            else:
                raise e


def publish_to_blogger(blog_id, access_token, title, html_content):
    """Pubblica il post su Blogger."""
    print("Pubblicazione post su Blogger...")
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts/"

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }

    payload = {
        "title": title,
        "content": html_content,
        "labels": ["Rassegna Stampa", "Prime Pagine", "Settimana"]
    }

    res = requests.post(url, headers=headers, json=payload, timeout=30)
    if res.status_code != 200:
        raise RuntimeError(f"Errore pubblicazione Blogger: {res.status_code} - {res.text}")

    post_data = res.json()
    post_id = post_data.get("id")
    post_url = post_data.get("url")
    print(f"[SUCCESS] Post pubblicato correttamente! ID: {post_id} - URL Canonico: {post_url}")
    return post_id, post_url


def main():
    tz_rome = zoneinfo.ZoneInfo("Europe/Rome")
    now_rome = datetime.datetime.now(tz_rome)
    today = now_rome.date()

    # Esegue la rassegna completa SOLO la domenica (weekday == 6)
    if today.weekday() != 6:
        print("[INFO] Oggi non è domenica: rassegna.py non pubblica nulla (gira solo la domenica).")
        return

    gemini_api_key = os.environ.get("GEMINI_API_KEY", "").strip("[] ")
    blog_id = os.environ.get("BLOGGER_BLOG_ID", "").strip("[] ")
    client_id = os.environ.get("BLOGGER_CLIENT_ID", "").strip("[] ")
    client_secret = os.environ.get("BLOGGER_CLIENT_SECRET", "").strip("[] ")
    refresh_token = os.environ.get("BLOGGER_REFRESH_TOKEN", "").strip("[] ")

    if not all([gemini_api_key, blog_id, client_id, client_secret, refresh_token]):
        raise ValueError("Verifica che tutte le variabili d'ambiente/secrets siano configurate.")

    # 1. Autenticazione e controllo anti-duplicato
    access_token = get_blogger_access_token(client_id, client_secret, refresh_token)
    today_formatted = today.strftime("%d/%m/%Y")
    saluto = get_saluto_festivita(today)

    existing_url = sunday_post_already_exists(blog_id, access_token, today_formatted)
    if existing_url:
        print(f"[INFO] Rassegna Stampa Domenicale già pubblicata oggi ({existing_url}). Stop.")
        return

    # 2. Estrazione dati settimanali e feed RSS mattutini
    live_news_context = fetch_weekly_news_rss()
    rss_headlines_html = build_rss_headlines_html()

    # 3. Inizializzazione Gemini Client
    gemini_client = genai.Client(api_key=gemini_api_key)

    sys_instruction = (
        "Sei uno studente di giurisprudenza di 23 anni, attivista politico e giornalista di orientamento liberal-conservatore. "
        "Scrivi la rassegna stampa domenicale basandoti TASSATIVAMENTE sulle notizie REALI della settimana fornite. "
        "Sii analitico, incisivo e orientato alle riforme, alla stabilità e allo sviluppo economico."
    )

    prompt = f"""
    OGGI È LA RASSEGNA STAMPA DOMENICALE DEL {today_formatted}.
    Ecco le NOTIZIE REALI estratte dagli ultimi 7 giorni:
    {live_news_context}

    REGOLE PER IL TITOLO:
- La prima riga DEVE essere il titolo della rassegna dentro <h1>...</h1>.
- Deve evidenziare i 2 o 3 fatti politici/economici chiave della settimana.

    STRUTTURA IN 6 CARD TEMATICHE (Solo tag HTML, no Markdown):
1. <div class="news-card"><div class="card-header"><h2>📌 Primo Piano & Attualità Settimanale</h2></div>...</div>
2. <div class="news-card"><div class="card-header"><h2>🏛️ Politica & Istituzioni</h2></div>...</div>
3. <div class="news-card"><div class="card-header"><h2>🌐 Esteri & Geopolitica</h2></div>...</div>
4. <div class="news-card"><div class="card-header"><h2>📰 Dalle Prime Pagine del Weekend</h2></div>...</div>
5. <div class="news-card"><div class="card-header"><h2>🗳️ Elezioni & Sondaggi</h2></div>...</div>
6. <div class="news-card"><div class="card-header"><h2>📈 Economia & Mercati</h2></div>...</div>

    Ogni card deve contenere una sintesi e terminare con la fonte:
    <div class="card-source">📰 Fonti della settimana: Nome Testata</div>
    """

    raw_html = generate_with_retry(gemini_client, prompt, sys_instruction)

    # Pulizia Output dell'AI
    cleaned_html = re.sub(r"^```html\s*", "", raw_html, flags=re.IGNORECASE)
    cleaned_html = re.sub(r"\s*```$", "", cleaned_html).strip()

    h1_match = re.search(r"<h1>(.*?)</h1>", cleaned_html, re.IGNORECASE | re.DOTALL)

    if h1_match:
        post_title = h1_match.group(1).strip()
        body_content = re.sub(r"<h1>.*?</h1>", "", cleaned_html, count=1, flags=re.IGNORECASE | re.DOTALL).strip()
    else:
        post_title = f"Rassegna Stampa Domenicale ({today_formatted}) – I fatti della settimana"
        body_content = cleaned_html

    custom_css = """
<style>
  .rassegna-container {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: #2c3e50;
    line-height: 1.6;
    max-width: 800px;
    margin: 0 auto;
    padding: 10px;
  }
  .rassegna-header-img {
    width: 100%;
    height: auto;
    border-radius: 12px;
    box-shadow: 0 4px 12px rgba(0,0,0,0.08);
    margin-bottom: 25px;
    display: block;
  }
  .news-card {
    background: #ffffff;
    border: 1px solid #eef2f5;
    border-left: 5px solid #1a365d;
    border-radius: 10px;
    box-shadow: 0 4px 15px rgba(0, 0, 0, 0.04);
    margin-bottom: 24px;
    padding: 20px 24px;
  }
  .card-header h2 {
    font-size: 1.25rem !important;
    color: #1a365d !important;
    margin: 0 !important;
    font-weight: 700 !important;
  }
  .card-body p {
    font-size: 1.02rem;
    color: #4a5568;
    margin-bottom: 12px;
  }
  .card-source {
    margin-top: 15px;
    padding: 6px 12px;
    border-radius: 6px;
    font-size: 0.88rem;
    font-weight: 600;
    color: #2b6cb0;
    background: #ebf8ff;
    display: inline-block;
  }
</style>
"""

    safe_headline = post_title.replace('"', '\\"')

    final_article_html = f"""
{custom_css}
<div class="rassegna-container">
  <img src="{HEADER_IMAGE_URL}" alt="{safe_headline}" class="rassegna-header-img" />
  <p style="font-size:1.05rem; color:#1e293b; margin-bottom:20px;">{saluto} da <strong>brunorachiele.it</strong>. Ecco la nostra rassegna stampa domenicale del <strong>{today_formatted}</strong> con l'analisi dei principali fatti politici, economici ed esteri della settimana.</p>
  {body_content}
  {rss_headlines_html}

  <div style="margin:22px auto; text-align:center;">
    {PERSONAL_AD_HTML}
  </div>

  <div style="text-align:center; margin:26px 0; padding:22px 18px; background:linear-gradient(135deg,#0b4a9f 0%,#1d4ed8 100%); border-radius:12px; color:#ffffff;">
    <p style="margin:0 0 12px; font-size:1.15rem; font-weight:700; color:#ffffff;">Sfoglia tutte le prime pagine dei quotidiani di oggi in alta risoluzione</p>
    <a href="{STATIC_PAGE_URL}" style="display:inline-block; background:#ffffff; color:#0b4a9f !important; font-weight:700; padding:12px 24px; border-radius:50px; text-decoration:none; box-shadow:0 4px 12px rgba(0,0,0,0.15);">
      Apri l'Edicola Digitale del {today_formatted} &rarr;
    </a>
  </div>
</div>
"""

    publish_to_blogger(blog_id, access_token, post_title, final_article_html)


if __name__ == "__main__":
    main()
