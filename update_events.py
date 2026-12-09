#!/usr/bin/env python3
"""抓 Pikmin Bloom 官方新聞 -> 與手動資料合併 -> 產生 docs/index.html。只用標準函式庫。"""
import json, re, html, sys, urllib.request, urllib.error, urllib.parse
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr = sys.stdout
except Exception:
    pass

ROOT = Path(__file__).parent
BASE = "https://pikminbloom.com"
LIST_URLS = [BASE + "/zh_hant/news", BASE + "/en/news", BASE + "/news", BASE + "/sitemap.xml",
             BASE + "/en/sitemap.xml", BASE + "/zh_hant/sitemap.xml"]
EXTRA_SLUGS = []            # 抓不到新聞列表時，可手動加 slug，例如 "jan27-communityday"
MAX_PAGES = 40
UA = {"User-Agent": "Mozilla/5.0 (personal pikmin events page)"}
MONTHS = {m: i + 1 for i, m in enumerate(
    "January February March April May June July August September October November December".split())}
MON = "(" + "|".join(MONTHS) + ")"
CATS = [("communityday", "社群日"), ("miniwalk", "迷你散步"), ("journey", "實體活動"),
        ("mushroom", "蘑菇"), ("collab", "聯名"), ("tour", "實體活動")]


def get(url, timeout=25):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def strip(t):
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", t))).strip()


def meta(page, prop):
    for pat in (r'<meta[^>]+(?:property|name)="%s"[^>]*content="([^"]*)"',
                r'<meta[^>]+content="([^"]*)"[^>]*(?:property|name)="%s"'):
        m = re.search(pat % re.escape(prop), page)
        if m:
            return html.unescape(m.group(1)).strip()
    return ""


SLUG = r"[a-z]{3,9}\d{2}-[a-z0-9-]{3,}"


def slugs_from(text):
    found = set(re.findall(r"/news/(%s)" % SLUG, text))
    found |= set(re.findall(r"[\"'](%s)[\"'?#]" % SLUG, text))   # JSON 裡只有 slug 的情況
    return sorted(found)


def guess_slugs():
    """官方每月社群日網址有固定規律，直接猜接下來幾個月（猜錯會是 404，會被安靜略過）。"""
    out, d = set(), date.today().replace(day=1)
    names = list(MONTHS)
    for k in range(-1, 4):
        y, mo = d.year + (d.month - 1 + k) // 12, (d.month - 1 + k) % 12
        for n in {names[mo][:3].lower(), names[mo].lower()}:
            out.add("%s%02d-communityday" % (n, y % 100))
    return out


def scan_scripts(url, text):
    """新聞列表若是 JS 動態載入，文章清單常藏在腳本檔裡：把頁面引用的腳本也掃一遍。"""
    found = set()
    for s in re.findall(r"<script[^>]+src=[\"']([^\"']+)[\"']", text)[:10]:
        full = urllib.parse.urljoin(url, s)
        print("     腳本:", full)
        try:
            js = get(full, timeout=40)
        except Exception as e:
            print("       讀取失敗:", e)
            continue
        c = slugs_from(js)
        found |= set(c)
        print("       %d bytes, %d 個 slug" % (len(js), len(c)))
        apis = sorted(set(re.findall(r"https?://[\w./-]+(?:\.json|/api/[\w./-]*|/rest/[\w./-]*|/v\d/[\w./-]*)", js)))[:8]
        for a in apis:
            print("       API?:", a)
        for rel in sorted(set(re.findall(r"[\"'](/[\w./-]+\.json)[\"']", js)))[:6]:
            full2 = urllib.parse.urljoin(url, rel)
            print("       JSON?:", full2)
            try:
                j = get(full2, timeout=30)
                c2 = slugs_from(j)
                found |= set(c2)
                print("         %d bytes, %d 個 slug" % (len(j), len(c2)))
            except Exception as e:
                print("         失敗:", e)
    return found


def diagnose(url, text):
    cands = slugs_from(text)
    print("  %s -> %d bytes, %d 個 slug" % (url, len(text), len(cands)))
    if not cands and "sitemap" not in url:
        print("     頁面文字:", strip(text)[:300])
        print("     連結樣本:", re.findall(r"href=[\"']([^\"']+)[\"']", text)[:10])
        cands = sorted(scan_scripts(url, text))
        print("     腳本合計找到 %d 個 slug" % len(cands))
    return cands


def parse_dates(text, year):
    m = re.search(r"Event Start:\s*(?:\w+day,\s*)?%s\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})?" % MON, text)
    if m:   # 常設迷你活動：開始日到當年年底
        y = int(m.group(3) or year)
        return date(y, MONTHS[m.group(1)], int(m.group(2))), date(y, 12, 31)
    m = re.search(r"%s\s+(\d{1,2})(?:st|nd|rd|th)?\b[^A-Za-z]{0,20}?(?:to|-|–|&|and)\s*(?:%s\s+)?(\d{1,2})" % (MON, MON), text)
    if m:
        y = year
        ym = re.search(r"\b(20\d{2})\b", text[m.start():m.start() + 120])
        if ym:
            y = int(ym.group(1))
        return date(y, MONTHS[m.group(1)], int(m.group(2))), date(y, MONTHS[m.group(3) or m.group(1)], int(m.group(4)))
    m = re.search(r"%s\s+(\d{1,2})(?:st|nd|rd|th)?\b" % MON, text)
    if m:
        d = date(year, MONTHS[m.group(1)], int(m.group(2)))
        return d, d
    return None


def kml_spots(mid):
    root = ET.fromstring(get("https://www.google.com/maps/d/kml?mid=%s&forcekml=1" % mid))
    out = []
    for pm in root.iter():
        if not pm.tag.endswith("Placemark"):
            continue
        name = next((c.text for c in pm.iter() if c.tag.endswith("name") and c.text), "")
        co = next((c.text for c in pm.iter() if c.tag.endswith("coordinates") and c.text), "")
        tup = co.split()
        if len(tup) != 1:
            continue
        p = tup[0].split(",")
        try:
            out.append({"n": name.strip(), "la": float(p[1]), "ln": float(p[0])})
        except (ValueError, IndexError):
            pass
    return out


def scrape(slug):
    en = get("%s/en/news/%s" % (BASE, slug))
    try:
        zh = get("%s/zh_hant/news/%s" % (BASE, slug))
    except Exception:
        zh = en
    year = 2000 + int(re.search(r"(\d{2})-", slug).group(1))
    dates = parse_dates(strip(en), year)
    if not dates:
        print("  略過（找不到日期）:", slug)
        return None
    title = re.sub(r"\s*[—-]\s*Pikmin Bloom\s*$", "", meta(zh, "og:title")) or slug
    desc = meta(zh, "og:description") or meta(en, "og:description")
    ev = {"id": slug, "s": dates[0].isoformat(), "e": dates[1].isoformat(), "t": title,
          "c": next((c for k, c in CATS if k in slug), "活動"),
          "d": desc[:200], "url": "%s/zh_hant/news/%s" % (BASE, slug)}
    mids = re.findall(r"google\.com/maps/d/(?:u/\d/)?(?:embed|viewer|edit)\?[^\"'\s]*?mid=([\w-]+)", en)
    if mids:
        ev["map"] = "https://www.google.com/maps/d/viewer?mid=" + mids[0]
        try:
            sp = kml_spots(mids[0])
            if sp:
                ev["spots"] = sp
                ev["loc"] = [round(sum(s["la"] for s in sp) / len(sp), 5),
                             round(sum(s["ln"] for s in sp) / len(sp), 5), "特殊地點中心附近"]
        except Exception as e:
            print("  KML 失敗:", slug, e)
    return ev


def load(p, default):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except Exception:
        return default


def build(events):
    tz = timezone(timedelta(hours=8))
    today = datetime.now(tz).date()
    keep = [e for e in events if date.fromisoformat(e["e"]) >= today - timedelta(days=90)]
    data = json.dumps({"events": keep, "updated": datetime.now(tz).strftime("%Y-%m-%d %H:%M")},
                      ensure_ascii=False).replace("<", "\\u003c")
    tpl = (ROOT / "template.html").read_text("utf-8")
    page = re.sub(r"/\*DATA\*/.*?/\*END\*/", lambda m: data, tpl, count=1, flags=re.S)
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs/index.html").write_text(page, "utf-8")
    (ROOT / "docs/events.json").write_text(json.dumps(keep, ensure_ascii=False, indent=1), "utf-8")
    print("完成：%d 筆活動" % len(keep))


def main():
    cache = load(ROOT / "data/scraped.json", {})
    slugs = set(EXTRA_SLUGS) | guess_slugs()
    for u in LIST_URLS:
        try:
            slugs |= set(diagnose(u, get(u)))
        except Exception as e:
            print("新聞列表失敗:", u, e)
    if not slugs:
        print("警告：沒抓到任何文章連結（列表可能是 JS 動態載入），請把 slug 加進 EXTRA_SLUGS")
    for s in sorted(slugs, key=slug_key, reverse=True)[:MAX_PAGES]:
        try:
            ev = scrape(s)
            if ev:
                cache[s] = ev
        except urllib.error.HTTPError as e:
            if e.code != 404:
                print("  失敗:", s, e)
        except Exception as e:
            print("  失敗:", s, e)
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data/scraped.json").write_text(json.dumps(cache, ensure_ascii=False, indent=1), "utf-8")
    manual = load(ROOT / "events.manual.json", [])
    replaced = {m["replaces"] for m in manual if m.get("replaces")}
    merged = [e for k, e in cache.items() if k not in replaced] + manual
    build(merged)


if __name__ == "__main__":
    main()
