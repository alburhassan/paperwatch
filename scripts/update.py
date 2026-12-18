#!/usr/bin/env python3
"""Refresh Paperwatch from Europe PMC and optional OpenAlex. Python stdlib only."""
import argparse
import datetime as dt
import email.utils
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
OPENALEX = "https://api.openalex.org/works"
UTC = dt.timezone.utc
DAY = dt.timedelta(days=1)
ALLOWED_TYPES = {"article", "review", "preprint", "letter", "editorial"}

class Plain(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
    def handle_data(self, data):
        self.parts.append(data)
    def handle_starttag(self, tag, attrs):
        if tag in {"p", "br", "div", "sec"}:
            self.parts.append(" ")
    def handle_endtag(self, tag):
        if tag in {"p", "div", "sec"}:
            self.parts.append(" ")

def plain(value):
    parser = Plain()
    parser.feed(str(value or ""))
    return " ".join(html.unescape("".join(parser.parts)).split())

def excerpt(value, limit=420):
    value = plain(value)
    return value if len(value) <= limit else value[:limit].rsplit(" ", 1)[0] + "…"

def norm(value):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().lower())

def clean_doi(value):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", str(value or "").strip(), flags=re.I).lower()

def safe_url(value):
    try:
        p = urllib.parse.urlsplit(str(value or ""))
        return str(value) if p.scheme in {"https", "http"} and p.netloc else ""
    except ValueError:
        return ""

def iso_date(value):
    try:
        return dt.date.fromisoformat(str(value)[:10]).isoformat()
    except (ValueError, TypeError):
        return ""

def author_initials(name):
    return "".join(p[0] for p in re.findall(r"[\w]+", str(name or "")) if p).upper()

def author_position(author, authors):
    """Position of configured author, if attributable from returned authorship metadata."""
    target_orcid = str(author.get("orcid", "")).strip().split("/")[-1]
    target_oa = str(author.get("openalex_id", "")).strip().split("/")[-1].upper()
    exact = [i for i, a in enumerate(authors)
             if (target_orcid and a.get("orcid") == target_orcid)
             or (target_oa and a.get("openalex_id") == target_oa)]
    if not exact and not target_orcid and not target_oa:
        exact = [i for i, a in enumerate(authors)
                 if norm(a.get("surname")) == norm(author.get("surname"))
                 and norm(a.get("initials")).startswith(norm(author.get("initials")))
                 and author.get("initials")]
    if len(exact) != 1:
        return "unknown"
    i = exact[0]
    return "sole" if len(authors) == 1 else "first" if i == 0 else "last" if i == len(authors)-1 else "middle"

def get_json(base, params):
    # Do not print URLs: an optional OpenAlex API key may be in the query.
    url = base + "?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Paperwatch-GitHubPages/1.0"})
            with urllib.request.urlopen(request, timeout=25) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {error.code}") from None
            why = f"HTTP {error.code}"
            try:
                delay = min(30, max(1, int(error.headers.get("Retry-After", 2 ** attempt))))
            except (ValueError, TypeError):
                delay = 2 ** attempt
        except (OSError, ValueError):
            why, delay = "network or invalid JSON response", 2 ** attempt
        if attempt < 2:
            time.sleep(delay)
    raise RuntimeError(why)

def epmc_author(a):
    identifier = a.get("authorId") or {}
    return {"name": plain(a.get("fullName") or " ".join(filter(None, [a.get("firstName"), a.get("lastName")]))),
            "surname": a.get("lastName") or "", "initials": a.get("initials") or author_initials(a.get("firstName")),
            "orcid": str(identifier.get("value", "")).split("/")[-1] if identifier.get("type") == "ORCID" else ""}

def parse_epmc(r):
    title = plain(r.get("title"))
    date = iso_date(r.get("firstPublicationDate"))
    if not title or not date or not r.get("id") or not r.get("source"):
        return None
    doi = clean_doi(r.get("doi"))
    src = r["source"]
    id_ = str(r["id"])
    # Exclude patents and unrelated database entries.
    if src not in {"MED", "PMC", "PPR", "AGR", "CBA", "ETH"}:
        return None
    eucid = f"epmc:{src}:{id_}"
    journal = (r.get("journalInfo") or {}).get("journal") or {}
    authors = [epmc_author(a) for a in (r.get("authorList") or {}).get("author", [])]
    names = [a["name"] for a in authors if a["name"]]
    if not names and r.get("authorString"):
        names = [plain(a) for a in r["authorString"].split(",")]
    return {
        "id": "doi:" + doi if doi else eucid,
        "aliases": [eucid] + (["doi:" + doi] if doi else []),
        "title": title, "date": date, "doi": doi,
        "url": "https://doi.org/" + doi if doi else f"https://europepmc.org/article/{src}/{id_}",
        "venue": plain(journal.get("title") or r.get("journalTitle") or (r.get("bookOrReportDetails") or {}).get("publisher") or ("Preprint" if src == "PPR" else src)),
        "type": "preprint" if src == "PPR" else "publication",
        "authors": names, "_authors": authors,
        "abstract": excerpt(r.get("abstractText")), "sources": ["Europe PMC"],
        "matches": [], "related": []
    }

def openalex_author(a):
    author = a.get("author") or {}
    name = plain(author.get("display_name") or a.get("raw_author_name"))
    parts = name.split()
    return {"name": name, "surname": parts[-1] if parts else "", "initials": author_initials(" ".join(parts[:-1])),
            "orcid": str(author.get("orcid") or "").split("/")[-1], "openalex_id": str(author.get("id") or "").split("/")[-1].upper()}

def parse_openalex(r):
    title = plain(r.get("display_name") or r.get("title"))
    date = iso_date(r.get("publication_date"))
    if not title or not date or not r.get("id") or r.get("type") not in ALLOWED_TYPES:
        return None
    aid = str(r["id"]).split("/")[-1]
    doi = clean_doi(r.get("doi"))
    authors = [openalex_author(a) for a in r.get("authorships", [])]
    loc = r.get("primary_location") or {}
    source = loc.get("source") or {}
    index = r.get("abstract_inverted_index") or {}
    words = sorted((pos, word) for word, positions in index.items() for pos in positions if isinstance(pos, int) and pos < 160)
    return {
        "id": "doi:" + doi if doi else "openalex:" + aid,
        "aliases": ["openalex:" + aid] + (["doi:" + doi] if doi else []),
        "title": title, "date": date, "doi": doi,
        "url": "https://doi.org/" + doi if doi else safe_url(loc.get("landing_page_url")) or f"https://openalex.org/{aid}",
        "venue": plain(source.get("display_name") or "OpenAlex"),
        "type": "preprint" if r["type"] == "preprint" else "publication",
        "authors": [a["name"] for a in authors if a["name"]], "_authors": authors,
        "abstract": excerpt(" ".join(word for _, word in words)),
        "sources": ["OpenAlex"], "matches": [], "related": []
    }

def get_epmc(query, start, end, limit):
    cursor = "*"
    result = []
    for _ in range(limit):
        payload = get_json(EPMC, {"query": f"({query}) AND FIRST_PDATE:[{start} TO {end}] sort_date:y",
            "format": "json", "resultType": "core", "pageSize": 100, "cursorMark": cursor})
        if "resultList" not in payload or "hitCount" not in payload:
            raise RuntimeError("unexpected Europe PMC response")
        rows = (payload.get("resultList") or {}).get("result", [])
        result.extend(rows)
        nxt = payload.get("nextCursorMark")
        if not rows or not nxt or nxt == cursor or len(result) >= int(payload.get("hitCount", len(result))):
            return [p for r in result if (p := parse_epmc(r))], False
        cursor = nxt
    return [p for r in result if (p := parse_epmc(r))], True

def get_openalex(author_id, start, end, limit, key):
    cursor = "*"
    rows = []
    for _ in range(limit):
        result = get_json(OPENALEX, {"filter": f"authorships.author.id:{author_id},from_publication_date:{start},to_publication_date:{end}",
            "sort": "publication_date:desc", "per_page": 100, "cursor": cursor, "api_key": key})
        if "results" not in result or "meta" not in result:
            raise RuntimeError("unexpected OpenAlex response")
        batch = result.get("results", [])
        rows.extend(batch)
        nxt = (result.get("meta") or {}).get("next_cursor")
        if not batch or not nxt or nxt == cursor or len(rows) >= int((result.get("meta") or {}).get("count", len(rows))):
            return [p for r in rows if (p := parse_openalex(r))], False
        cursor = nxt
    return [p for r in rows if (p := parse_openalex(r))], True

def make_epmc_query(author):
    orcid = str(author.get("orcid") or "").strip().split("/")[-1]
    if orcid:
        return f'AUTHORID:"{orcid}"'
    return author.get("europe_pmc_query") or ""

def validate(config):
    all_ids = [item.get("id") for key in ("authors", "topics") for item in config.get(key, [])]
    if not all_ids or len(set(all_ids)) != len(all_ids) or any(not re.fullmatch(r"[a-z0-9_-]+", str(i)) for i in all_ids):
        raise ValueError("Watchlist IDs must be unique, non-empty lowercase slugs.")
    if not 1 <= int(config["lookback_days"]) <= int(config["retention_days"]) <= 3650:
        raise ValueError("Set 1 <= lookback_days <= retention_days <= 3650.")
    if not 1 <= int(config["max_pages_per_query"]) <= 50:
        raise ValueError("max_pages_per_query must be 1–50.")
    for key in ("authors", "topics"):
        for item in config.get(key, []):
            if not item.get("name"):
                raise ValueError(f"Watchlist item {item['id']} needs name.")
            if key == "topics" and not item.get("query"):
                raise ValueError(f"Topic {item['id']} needs query.")
            oa = str(item.get("openalex_id") or "").split("/")[-1].upper()
            if oa and not re.fullmatch(r"A\d+", oa):
                raise ValueError(f"Invalid OpenAlex ID for {item['id']}.")
            orcid = str(item.get("orcid") or "").split("/")[-1]
            if orcid and not re.fullmatch(r"\d{4}-\d{4}-\d{4}-[\dX]{4}", orcid):
                raise ValueError(f"Invalid ORCID format for {item['id']}.")
            if key == "authors" and not (make_epmc_query(item) or oa):
                raise ValueError(f"Author {item['id']} needs a query, ORCID or OpenAlex ID.")

def matches_union(a, b):
    result = {}
    for match in a+b:
        ident = (match["kind"], match["id"])
        prev = result.get(ident)
        if prev is None or (match.get("method") == "id" and prev.get("method") != "id") or (match.get("method") == prev.get("method") and match.get("position") not in (None, "unknown") and prev.get("position") in (None, "unknown")):
            result[ident] = match
    return sorted(result.values(), key=lambda m: (m["kind"], m["id"]))

def merge(old, new):
    # Retain stable IDs for bookmarks and RSS; prefer freshly returned metadata,
    # fill missing fields from records already stored.
    out = {**old, **{k:v for k,v in new.items() if k not in {"id","aliases","first_seen","matches","sources","related","_authors"} and v not in (None, "", [])}}
    out["id"] = old["id"]
    out["aliases"] = sorted(set(old.get("aliases", [old["id"]]) + new.get("aliases", [new["id"]]) + [old["id"],new["id"]]))
    out["sources"] = sorted(set(old.get("sources", []) + new.get("sources", [])))
    out["matches"] = matches_union(old.get("matches", []), new.get("matches", []))
    # Preserve known preprint type if another index represents the same DOI generically.
    if "preprint" in (old.get("type"), new.get("type")):
        out["type"] = "preprint"
    if out.get("doi"):
        out["url"] = "https://doi.org/" + out["doi"]
    out["first_seen"] = min(old.get("first_seen", "9999"), new.get("first_seen", "9999"))
    return out

def merge_records(existing, fetched, today, cutoff, allowed_ids):
    db = {}
    alias_index = {}
    def add(p):
        p = {k:v for k,v in p.items() if k != "_authors"}
        p["first_seen"] = p.get("first_seen") or today
        aliases = set(p.get("aliases", []) + [p["id"]])
        found = sorted({alias_index[a] for a in aliases if a in alias_index}, key=lambda key: (db[key]["first_seen"], key))
        if found:
            primary = found[0]
            for other in found[1:]:
                db[primary] = merge(db[primary], db.pop(other))
            db[primary] = merge(db[primary], p)
        else:
            primary = p["id"]
            db[primary] = p
        for a in db[primary].get("aliases", []) + [primary]:
            alias_index[a] = primary
    for p in existing+fetched:
        add(p)
    rows = []
    for p in db.values():
        p["matches"] = [m for m in p.get("matches", []) if m["id"] in allowed_ids]
        if p["matches"] and cutoff <= p["date"] <= today:
            p["related"] = []
            rows.append(p)
    # Only suggest same-title, same-first-author preprint/publication pairs.
    # Distinct DOIs remain distinct records; no guess is treated as a verified link.
    buckets = {}
    for p in rows:
        if p.get("authors") and len(norm(p["title"])) >= 25:
            key = (norm(p["title"]),norm(p["authors"][0]))
            buckets.setdefault(key, []).append(p)
    for group in buckets.values():
        for p in group:
            p["related"] = [{"id": q["id"], "type":q["type"], "url":q["url"]} for q in group if q["type"] != p["type"]]
    return sorted(rows, key=lambda p: (p["date"], p["title"]), reverse=True)

def atomic_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    tmp.replace(path)

def generate_rss(path, config, papers, now, base_url):
    root = ET.Element("rss", {"version":"2.0", "xmlns:atom":"http://www.w3.org/2005/Atom"})
    channel = ET.SubElement(root,"channel")
    def element(parent, key, value, attrs=None):
        node = ET.SubElement(parent,key,attrs or {})
        node.text = str(value)
        return node
    element(channel,"title",config["site_title"])
    element(channel,"link",base_url or "https://github.com/")
    element(channel,"description","Recent tracked research publications and preprints")
    element(channel,"lastBuildDate",email.utils.format_datetime(now))
    if base_url:
        ET.SubElement(channel,"atom:link",{"href":base_url.rstrip("/")+"/feed.xml","rel":"self","type":"application/rss+xml"})
    for p in sorted(papers, key=lambda x: (x["first_seen"],x["date"]), reverse=True)[:120]:
        item = ET.SubElement(channel,"item")
        element(item,"title",p["title"])
        element(item,"link",p["url"])
        element(item,"guid",p["id"],{"isPermaLink":"false"})
        # Feed pubDate is discovery date so newly indexed older articles still appear.
        discovery = dt.datetime.combine(dt.date.fromisoformat(p["first_seen"]),dt.time(),tzinfo=UTC)
        element(item,"pubDate",email.utils.format_datetime(discovery))
        element(item,"description",f"Published {p['date']} · {p['venue']} · {', '.join(p['authors'])}. {p.get('abstract','')}")
        element(item,"category",p["type"])
    ET.indent(root)
    temp = path.with_suffix(".xml.tmp")
    ET.ElementTree(root).write(temp, encoding="utf-8", xml_declaration=True)
    ET.parse(temp)
    temp.replace(path)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT/"watchlist.json")
    parser.add_argument("--site-dir", type=Path, default=ROOT/"site")
    parser.add_argument("--site-url", default=os.getenv("SITE_URL",""))
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    validate(config)
    now = dt.datetime.now(UTC)
    today = now.date().isoformat()
    start = (now.date() - DAY*int(config["lookback_days"])).isoformat()
    cutoff = (now.date() - DAY*int(config["retention_days"])).isoformat()
    limit = int(config["max_pages_per_query"])
    path = args.site_dir/"data"/"papers.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"papers":[]}
    fetched, warnings = [], []
    successes, attempted = 0, 0
    key = os.getenv("OPENALEX_API_KEY", "").strip()
    def fetch(item, kind, method, source, fn):
        nonlocal successes, attempted
        attempted += 1
        label = f"{item['name']} ({source})"
        try:
            papers, capped = fn()
            successes += 1
            if capped:
                warnings.append(f"{label}: query reached its page limit; older matching results may be omitted.")
            for p in papers:
                p["matches"].append({"id":item["id"],"kind":kind,"method":method,
                    "position":author_position(item,p["_authors"]) if kind == "author" else None})
                fetched.append(p)
            print(f"{label}: {len(papers)} records", flush=True)
        except (RuntimeError, TypeError, ValueError, KeyError, AttributeError) as err:
            warnings.append(f"{label}: {err if isinstance(err, RuntimeError) else 'unexpected response format'}; retained previous results.")
            print(warnings[-1], file=sys.stderr, flush=True)
        time.sleep(0.15)
    for author in config.get("authors", []):
        query = make_epmc_query(author)
        if query:
            fetch(author,"author","id" if author.get("orcid") else "name","Europe PMC",lambda: get_epmc(query,start,today,limit))
        oa = str(author.get("openalex_id") or "").split("/")[-1].upper()
        if oa:
            if key:
                fetch(author,"author","id","OpenAlex",lambda: get_openalex(oa,start,today,limit,key))
            else:
                warnings.append(f"{author['name']}: OpenAlex skipped; configure OPENALEX_API_KEY.")
    for topic in config.get("topics", []):
        fetch(topic,"topic","keyword","Europe PMC",lambda: get_epmc(topic["query"],start,today,limit))
    ids = {i["id"] for i in config.get("authors", [])+config.get("topics", [])}
    papers = merge_records(previous.get("papers",[]), fetched, today, cutoff, ids)
    if not successes:
        warnings.append("No queries succeeded. Publication history has been preserved; check configuration or Action logs.")
        # Do not age out or remove records on a total outage.
        papers = previous.get("papers",[])
    base_url = safe_url(args.site_url)
    repository_url = safe_url(os.getenv("REPOSITORY_URL",""))
    payload = {"version":1,"updated_at":now.isoformat(),"last_success_at":now.isoformat() if successes else previous.get("last_success_at"), 
               "queries_successful":successes,"queries_attempted":attempted,"warnings":warnings,"papers":papers}
    atomic_json(path,payload)
    atomic_json(args.site_dir/"data"/"watchlist.json",{**config,"repository_url":repository_url,"site_url":base_url})
    generate_rss(args.site_dir/"feed.xml",config,papers,now,base_url)
    print(f"Saved {len(papers)} papers. {successes}/{attempted} successful queries, {len(warnings)} warning(s).")

if __name__ == "__main__":
    main()
