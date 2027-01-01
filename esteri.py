import os
import json
import html
import datetime
import zoneinfo
import feedparser
import requests
from email.utils import parsedate_to_datetime
from bs4 import BeautifulSoup

BLOG_ID = "2828536092616384362"
PAGE_ID = "7515229457945709243"
PAGE_URL = "https://www.brunorachiele.it/p/esteri.html"
PAGE_TITLE = "Esteri"

INDEXNOW_KEY = "40fdab010a5d403789a944cc8d033336"
INDEXNOW_HOST = "www.brunorachiele.it"

FEEDS = [
    {"nome": "ANSA Mondo", "url": "https://www.ansa.it/sito/notizie/mondo/mondo_rss.xml"},
    {"nome": "Corriere Esteri", "url": "https://www.corriere.it/dynamic-feed/rss/section/Esteri.xml"},
    {"nome": "La Repubblica Esteri", "url": "https://www.repubblica.it/rss/esteri/rss2.0.xml"},
    {"nome": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
]

AREA_KEYWORDS = {
    "europa": ["europa", "ue ", "unione europea", "bruxelles", "francia", "germania", "spagna", "regno unito", "ucraina", "russia", "parigi", "berlino", "londra", "madrid", "polonia", "nato", "europe"],
    "america": ["usa", "stati uniti", "washington", "america", "new york", "brasile", "messico", "canada", "argentina", "trump", "biden", "casa bianca", "cuba", "venezuela", "us "],
    "medio-oriente": ["medio oriente", "israele", "gaza", "libano", "iran", "siria", "iraq", "giordania", "yemen", "arabia saudita", "qatar", "gerusalemme", "netanyahu", "hamas", "hezbollah", "middle east"],
    "asia": ["asia", "giappone", "india", "corea", "pakistan", "indonesia", "tokyo", "nuova delhi", "seul", "filippine", "vietnam", "thailandia", "japan", "mongolia"],
    "africa": ["africa", "egitto", "nigeria", "sudafrica", "marocco", "tunisia", "libia", "kenya", "etiopia", "algeria", "sudan", "congo", "cairo", "somalia"],
    "cina": ["cina", "pechino", "xi jinping", "taiwan", "hong kong", "shanghai", "china", "beijing"],
}


def get_blogger_access_token(client_id, client_secret, refresh_token):
    url = "https://oauth2.googleapis.com/token"
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    res = requests.post(url, data=payload, timeout=30)
    if res.status_code != 200:
        raise RuntimeError(f"Errore OAuth Google: {res.status_code} - {res.text}")
    return res.json().get("access_token")


def detect_areas(text):
    t = text.lower()
    areas = ["mondo"]
    for area, keywords in AREA_KEYWORDS.items():
        if any(k in t for k in keywords):
            areas.append(area)
    return " ".join(areas)


def clean_html_text(raw, max_len=None):
    txt = " ".join(BeautifulSoup(raw or "", "html.parser").get_text().split())
    if max_len and len(txt) > max_len:
        txt = txt[: max_len - 3].rsplit(" ", 1)[0] + "..."
    return txt


def fetch_world_news(tz_rome):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    }
    items = []
    seen_titles = set()

    for feed in FEEDS:
        try:
            r = requests.get(feed["url"], headers=headers, timeout=15)
            if r.status_code != 200:
                continue
            parsed = feedparser.parse(r.content)
            for entry in parsed.entries[:20]:
                title = clean_html_text(entry.get("title", ""))
                link = (entry.get("link") or "").strip()
                if not title or not link:
                    continue

                key_t = title.lower()
                if key_t in seen_titles:
                    continue
                seen_titles.add(key_t)

                desc = clean_html_text(entry.get("summary") or entry.get("description") or "", max_len=160)
                if desc.lower() == key_t:
                    desc = ""

                pub_raw = entry.get("published") or entry.get("updated") or ""
                dt = datetime.datetime.now(tz_rome)
                if pub_raw:
                    try:
                        parsed_dt = parsedate_to_datetime(pub_raw)
                        if parsed_dt.tzinfo is None:
                            parsed_dt = parsed_dt.replace(tzinfo=datetime.timezone.utc)
                        dt = parsed_dt.astimezone(tz_rome)
                    except Exception:
                        pass

                areas = detect_areas(f"{title} {desc}")
                items.append({
                    "fonte": feed["nome"],
                    "titolo": title,
                    "desc": desc,
                    "link": link,
                    "dt": dt,
                    "date_str": dt.strftime("%d/%m %H:%M"),
                    "areas": areas,
                })
        except Exception as e:
            print(f"[-] Errore feed {feed['nome']}: {e}")

    items.sort(key=lambda x: x["dt"], reverse=True)
    return items[:40]


def build_page_html(items, now_rome):
    updated_str = now_rome.strftime("%d/%m/%Y alle %H:%M")

    cards_html = []
    for it in items:
        safe_fonte = html.escape(it["fonte"])
        safe_title = html.escape(it["titolo"])
        safe_desc = html.escape(it["desc"])
        safe_link = html.escape(it["link"], quote=True)
        safe_date = html.escape(it["date_str"])
        desc_tag = f'<p class="br-news-desc">{safe_desc}</p>' if safe_desc else ""

        cards_html.append(
            f'<article class="br-news-card" data-areas="{it["areas"]}">'
            f'<div>'
            f'<div class="br-news-top">'
            f'<span class="br-news-source">{safe_fonte}</span>'
            f'<span class="br-news-date">{safe_date}</span>'
            f'</div>'
            f'<h3 class="br-news-title"><a href="{safe_link}" target="_blank" rel="noopener noreferrer">{safe_title}</a></h3>'
            f'{desc_tag}'
            f'</div>'
            f'</article>'
        )

    grid_content = "\n".join(cards_html)

    return f"""<!-- Dati Strutturati SEO / GEO per Google e AI -->
<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": "CollectionPage",
  "@id": "https://www.brunorachiele.it/p/esteri.html#webpage",
  "url": "https://www.brunorachiele.it/p/esteri.html",
  "name": "Esteri e Notizie dal Mondo | brunorachiele.it",
  "description": "Aggiornamenti dalle principali agenzie e testate internazionali: Europa, America, Medio Oriente, Asia, Africa e Cina su brunorachiele.it.",
  "inLanguage": "it-IT",
  "image": "https://static.brunorachiele.it/internazionale.png",
  "dateModified": "{now_rome.isoformat()}",
  "isPartOf": {{
    "@type": "WebSite",
    "@id": "https://www.brunorachiele.it/#website",
    "name": "brunorachiele.it",
    "url": "https://www.brunorachiele.it/"
  }},
  "publisher": {{
    "@type": "NewsMediaOrganization",
    "name": "brunorachiele.it",
    "url": "https://www.brunorachiele.it/"
  }}
}}
</script>

<div class="br-world-wrap">
  <figure class="br-world-cover">
    <img src="https://static.brunorachiele.it/internazionale.png"
         alt="Esteri e notizie internazionali su brunorachiele.it"
         loading="eager" />
  </figure>

  <p class="br-world-lead">
    Aggiornamenti di geopolitica, diplomazia, economia globale e attualità dalle principali agenzie e testate internazionali, filtrati per area geografica.
    <span style="display:block; margin-top:4px; font-size:0.82rem; color:#6b7280;">Ultimo aggiornamento: <strong>{updated_str}</strong></span>
  </p>

  <nav class="br-world-tabs" aria-label="Aree geografiche">
    <button class="br-tab active" data-area="mondo">Mondo</button>
    <button class="br-tab" data-area="europa">Europa</button>
    <button class="br-tab" data-area="america">America</button>
    <button class="br-tab" data-area="medio-oriente">Medio Oriente</button>
    <button class="br-tab" data-area="asia">Asia</button>
    <button class="br-tab" data-area="africa">Africa</button>
    <button class="br-tab" data-area="cina">Cina</button>
  </nav>

  <div id="br-world-empty" class="br-world-status" style="display:none;">
    Nessuna notizia recente trovata per questa area.
  </div>
  <div id="br-world-grid" class="br-world-grid">
    {grid_content}
  </div>

  <section class="br-world-seo">
    <h2>Aree geografiche seguite</h2>
    <div class="br-world-seo-grid">
      <div>
        <h3>Europa e Unione Europea</h3>
        <p>Istituzioni comunitarie, elezioni nazionali, politica estera europea, energia, mercati e rapporti diplomatici nel continente.</p>
      </div>
      <div>
        <h3>America</h3>
        <p>Politica statunitense, Casa Bianca, elezioni e aggiornamenti da Canada, Messico, Brasile e America Latina.</p>
      </div>
      <div>
        <h3>Medio Oriente</h3>
        <p>Crisi regionali, accordi diplomatici, rotte energetiche e sviluppi politici tra Israele, Gaza, Libano, Iran e Paesi del Golfo.</p>
      </div>
      <div>
        <h3>Asia e Cina</h3>
        <p>Geopolitica dell'Indo-Pacifico, Pechino, Taiwan, Giappone, India, Corea e nuovi equilibri commerciali ed economici mondiali.</p>
      </div>
      <div>
        <h3>Africa</h3>
        <p>Sviluppi politici, cooperazione internazionale, sicurezza, risorse naturali e rapporti con l'Unione Europea nel continente africano.</p>
      </div>
    </div>
    <p class="br-world-note">
      <em>Fonti aggregate:</em> ANSA Mondo, Corriere della Sera Esteri, la Repubblica Esteri e BBC World. Ogni articolo rimanda direttamente alla testata originale.
    </p>
  </section>
</div>

<style>
  .br-world-wrap {{
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif;
    color: #111827;
    margin: 0;
    padding: 0;
  }}
  .br-world-cover {{
    margin: 0 0 14px 0;
    padding: 0;
    border-radius: 4px;
    overflow: hidden;
    border: 1px solid #e5e7eb;
    background: #f3f4f6;
  }}
  .br-world-cover img {{
    display: block;
    width: 100%;
    height: auto;
    aspect-ratio: 16 / 9;
    object-fit: cover;
  }}
  .br-world-lead {{
    margin: 0 0 16px 0;
    font-size: 0.96rem;
    line-height: 1.5;
    color: #374151;
    border-left: 3px solid #004b93;
    padding-left: 12px;
  }}
  .br-world-tabs {{
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    border-top: 2px solid #004b93;
    border-bottom: 1px solid #d1d5db;
    padding: 0;
    margin-bottom: 20px;
    background: #f9fafb;
  }}
  .br-tab {{
    background: transparent;
    color: #1f2937;
    border: none;
    border-bottom: 3px solid transparent;
    padding: 10px 14px;
    font-size: 0.85rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    cursor: pointer;
    transition: color 0.15s ease, border-color 0.15s ease, background 0.15s ease;
  }}
  .br-tab:hover {{
    color: #004b93;
    background: #eff6ff;
  }}
  .br-tab.active {{
    color: #004b93;
    border-bottom-color: #004b93;
    background: #ffffff;
  }}
  .br-world-status {{
    padding: 28px 16px;
    text-align: center;
    color: #6b7280;
    font-size: 0.92rem;
    border: 1px dashed #d1d5db;
    margin-bottom: 24px;
  }}
  .br-world-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px 24px;
    margin-bottom: 30px;
  }}
  @media (max-width: 680px) {{
    .br-world-grid {{
      grid-template-columns: 1fr;
      gap: 16px;
    }}
  }}
  .br-news-card {{
    background: #ffffff;
    border-top: 1px solid #e5e7eb;
    border-bottom: 1px solid #e5e7eb;
    padding: 14px 0 12px 0;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .br-news-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 6px;
  }}
  .br-news-source {{
    font-size: 0.7rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #004b93;
  }}
  .br-news-date {{
    font-size: 0.7rem;
    color: #6b7280;
    white-space: nowrap;
  }}
  .br-news-title {{
    font-family: 'Georgia', 'Times New Roman', serif;
    font-size: 1.08rem;
    line-height: 1.3;
    color: #111827;
    margin: 0 0 8px 0;
    font-weight: 700;
  }}
  .br-news-title a {{
    color: inherit;
    text-decoration: none;
  }}
  .br-news-title a:hover {{
    color: #004b93;
    text-decoration: underline;
  }}
  .br-news-desc {{
    font-size: 0.85rem;
    line-height: 1.48;
    color: #4b5563;
    margin: 0;
  }}
  .br-world-seo {{
    border-top: 2px solid #111827;
    padding-top: 18px;
    margin-top: 12px;
  }}
  .br-world-seo h2 {{
    font-family: 'Georgia', 'Times New Roman', serif;
    font-size: 1.2rem;
    color: #111827;
    margin: 0 0 12px 0;
  }}
  .br-world-seo-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
    gap: 14px 18px;
  }}
  .br-world-seo h3 {{
    font-size: 0.88rem;
    font-weight: 700;
    color: #004b93;
    margin: 0 0 3px 0;
  }}
  .br-world-seo p {{
    font-size: 0.82rem;
    line-height: 1.45;
    color: #4b5563;
    margin: 0;
  }}
  .br-world-note {{
    margin-top: 16px !important;
    padding-top: 10px;
    border-top: 1px solid #e5e7eb;
    font-size: 0.78rem !important;
    color: #6b7280 !important;
  }}
</style>

<script>
(function() {{
  const tabs = document.querySelectorAll(".br-tab");
  const cards = document.querySelectorAll(".br-news-card");
  const emptyBox = document.getElementById("br-world-empty");

  function filterArea(area) {{
    let visible = 0;
    cards.forEach(card => {{
      const areas = (card.getAttribute("data-areas") || "").split(" ");
      const show = area === "mondo" || areas.includes(area);
      card.style.display = show ? "flex" : "none";
      if (show) visible++;
    }});
    emptyBox.style.display = visible === 0 ? "block" : "none";
  }}

  function setActiveTab(area) {{
    tabs.forEach(btn => {{
      btn.classList.toggle("active", btn.getAttribute("data-area") === area);
    }});
  }}

  tabs.forEach(btn => {{
    btn.addEventListener("click", function() {{
      const area = this.getAttribute("data-area");
      setActiveTab(area);
      history.replaceState(null, "", "#" + area);
      filterArea(area);
    }});
  }});

  const hash = window.location.hash.replace("#", "").toLowerCase();
  const validAreas = Array.from(tabs).map(b => b.getAttribute("data-area"));
  const initialArea = validAreas.includes(hash) ? hash : "mondo";
  setActiveTab(initialArea);
  filterArea(initialArea);
}})();
</script>"""


def update_blogger_page(blog_id, page_id, access_token, title, content):
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/pages/{page_id}"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "title": title,
        "content": content,
    }
    res = requests.patch(url, headers=headers, json=payload, timeout=30)
    if res.status_code != 200:
        raise RuntimeError(f"Errore aggiornamento pagina Esteri: {res.status_code} - {res.text}")
    print(f"[SUCCESS] Pagina Esteri aggiornata! URL: {res.json().get('url')}")


def notify_indexnow(url):
    try:
        payload = {
            "host": INDEXNOW_HOST,
            "key": INDEXNOW_KEY,
            "keyLocation": f"https://{INDEXNOW_HOST}/{INDEXNOW_KEY}.txt",
            "urlList": [url],
        }
        r = requests.post("https://api.indexnow.org/indexnow", json=payload, timeout=15)
        print(f"[IndexNow] Stato notifica per {url}: HTTP {r.status_code}")
    except Exception as e:
        print(f"[-] Avviso IndexNow: {e}")


def main():
    tz_rome = zoneinfo.ZoneInfo("Europe/Rome")
    now_rome = datetime.datetime.now(tz_rome)

    blog_id = os.environ.get("BLOGGER_BLOG_ID", "").strip("[] ") or BLOG_ID
    client_id = os.environ.get("BLOGGER_CLIENT_ID", "").strip("[] ")
    client_secret = os.environ.get("BLOGGER_CLIENT_SECRET", "").strip("[] ")
    refresh_token = os.environ.get("BLOGGER_REFRESH_TOKEN", "").strip("[] ")

    if not all([blog_id, client_id, client_secret, refresh_token]):
        raise ValueError("Mancano i secrets Blogger nelle variabili d'ambiente.")

    access_token = get_blogger_access_token(client_id, client_secret, refresh_token)
    items = fetch_world_news(tz_rome)
    print(f"[+] Totale notizie internazionali estratte: {len(items)}")

    if not items:
        print("[-] Nessuna notizia estratta, pagina non sovrascritta.")
        return

    page_html = build_page_html(items, now_rome)
    update_blogger_page(blog_id, PAGE_ID, access_token, PAGE_TITLE, page_html)
    notify_indexnow(PAGE_URL)


if __name__ == "__main__":
    main()
