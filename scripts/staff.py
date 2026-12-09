"""Personale docente e ricercatore per ateneo (MUR · USTAT, open data).

Serve al riquadro "Rapporto con il personale". Il modulo non blocca mai l'aggiornamento
dei risultati PRIN: se il portale non risponde o il file cambia formato, il riquadro
resta nascosto e il motivo compare in "Metodo e fonti".
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

HOSTS = {"dati-ustat.mur.gov.it", "ustat.mur.gov.it"}
API = "https://dati-ustat.mur.gov.it/api/3/action/"
MAX_AGE_DAYS = 30
MAX_BYTES = 80_000_000
# Docenti e ricercatori eleggibili (ordinari, associati, ricercatori) in atenei statali e non statali.
PLAUSIBLE_TOTAL = (40_000, 100_000)
STOP = {
    "universita", "universitaria", "universitario", "degli", "studi", "di", "del", "della", "dei",
    "delle", "dell", "dello", "e", "ed", "la", "il", "lo", "le", "l", "in", "per", "statale", "non",
}
UNIVERSITY_HINT = re.compile(r"univers|politecnic|scuola|iuav|luiss|bocconi|sissa|normale")


def fold(value: object) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()


def fetch(url: str, accept: str = "*/*") -> bytes:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host not in HOSTS:
        raise ValueError(f"Sorgente non autorizzata: {host}")
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; PRINObservatory/1.0; public-data-research)",
        "Accept": accept,
    })
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                final = urllib.parse.urlsplit(response.geturl()).hostname or ""
                if final not in HOSTS:
                    raise ValueError(f"Reindirizzamento non autorizzato: {final}")
                data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise ValueError("File troppo grande")
                return data
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            last_error = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Download non riuscito: {url} ({last_error})")


# ---------------------------------------------------------------- scelta del file

def rank_resources(packages: list[dict]) -> list[dict]:
    """Ordina i file CSV candidati: prima i dataset più recenti, poi quelli per area disciplinare."""
    seen, found = set(), []
    for pkg in packages:
        title = f"{pkg.get('title', '')} {pkg.get('name', '')}"
        if not re.search(r"personale[\s_-]*universitari", title, re.I):
            continue
        years = [int(y) for y in re.findall(r"20\d\d", title)]
        newest = max(years) if years else 0
        for res in pkg.get("resources", []) or []:
            url = res.get("url") or ""
            is_csv = (res.get("format") or "").upper() == "CSV" or url.lower().split("?")[0].endswith(".csv")
            if not is_csv or url in seen:
                continue
            seen.add(url)
            label = fold(f"{res.get('name', '')} {res.get('description', '')} {url}")
            score = 0
            score += 3 if re.search(r"area[\s_-]*scientifico|area[\s_-]*sd", label) else 0
            score += 1 if re.search(r"docent|ricercator", label) else 0
            score -= 5 if re.search(r"tecnic|amministrativ|collaborator|linguistic", label) else 0
            found.append({"url": url, "title": str(pkg.get("title") or pkg.get("name") or ""),
                          "year": newest, "score": score})
    return sorted(found, key=lambda c: (-c["year"], -c["score"]))


# ---------------------------------------------------------------- lettura del CSV

def classify(desc: str) -> str | None:
    d = fold(desc)
    if re.search(r"assegn|contratto|tecnic|amministrativ|lettor|collaborator|esperti|dottorand|specializzand|straordinar", d):
        return None
    if re.search(r"\bii\s*fascia\b|seconda\s*fascia|associat", d):
        return "assoc"
    if re.search(r"\bi\s*fascia\b|prima\s*fascia|ordinari", d):
        return "ord"
    if "ricercator" in d:
        return "ric"
    return None


def to_number(value: object) -> float:
    text = str(value or "").strip().replace(" ", "")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", text):  # 1.234 = milleduecentotrentaquattro (i conteggi sono interi)
        text = text.replace(".", "")
    elif "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    return float(text) if text else 0.0


def decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def parse_csv(raw: bytes) -> dict:
    text = decode(raw)
    head = text[:4096]
    delimiter = ";" if head.count(";") > head.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    columns = {re.sub(r"\s+", "_", (name or "").replace("\\", "").strip().upper()): name for name in (reader.fieldnames or [])}
    name_col, count_col = columns.get("NOME_ATENEO"), columns.get("N_PERS_DR")
    desc_col, code_col = columns.get("DESC_QUALIFICA"), columns.get("COD_QUALIFICA")
    year_col, ateneo_code_col = columns.get("ANNO"), columns.get("COD_ATENEO")
    if not name_col or not count_col or not (desc_col or code_col):
        raise ValueError(f"Colonne attese non trovate: {sorted(columns)}")
    rows = list(reader)
    years = sorted({int(to_number(r[year_col])) for r in rows if year_col and str(r.get(year_col, "")).strip()})
    year = years[-1] if years else 0
    atenei: dict[str, dict] = {}
    qualifiche: dict[str, dict] = {}
    for row in rows:
        if year_col and str(row.get(year_col, "")).strip() and int(to_number(row[year_col])) != year:
            continue
        label = (row.get(desc_col) if desc_col else "") or (row.get(code_col) if code_col else "") or ""
        kind = classify(label)
        number = to_number(row.get(count_col))
        info = qualifiche.setdefault(label.strip(), {"classe": kind, "n": 0})
        info["n"] += int(number)
        if kind is None:
            continue
        name = str(row.get(name_col) or "").strip()
        code = str(row.get(ateneo_code_col) or "").strip() if ateneo_code_col else ""
        entry = atenei.setdefault(code or name, {"code": code, "name": name, "ord": 0, "assoc": 0, "ric": 0})
        entry[kind] += int(round(number))
    for entry in atenei.values():
        entry["total"] = entry["ord"] + entry["assoc"] + entry["ric"]
    return {
        "year": year,
        "asOf": f"{year}-12-31" if year else None,
        "atenei": sorted(atenei.values(), key=lambda e: e["name"]),
        "qualifiche": dict(sorted(qualifiche.items())),
    }


def check_plausible(result: dict) -> None:
    total = sum(e["total"] for e in result["atenei"])
    low, high = PLAUSIBLE_TOTAL
    if not result["atenei"] or not low <= total <= high:
        raise ValueError(f"Totale nazionale non plausibile: {total} (atenei: {len(result['atenei'])})")


def fetch_latest(get=fetch) -> dict:
    packages, notes = [], []
    for query in ("personale universitario", "personale docente ricercatore ateneo"):
        url = API + "package_search?" + urllib.parse.urlencode({"q": query, "rows": 50})
        try:
            payload = json.loads(get(url, "application/json"))
            if payload.get("success"):
                packages += payload.get("result", {}).get("results", [])
        except Exception as exc:  # noqa: BLE001 - qualsiasi errore di rete o formato
            notes.append(f"{query}: {exc}")
    candidates = rank_resources(packages)
    if not candidates:
        raise RuntimeError("Nessun file CSV del personale universitario trovato sul portale USTAT " + "; ".join(notes))
    for candidate in candidates[:5]:
        try:
            result = parse_csv(get(candidate["url"], "text/csv,*/*"))
            check_plausible(result)
            result["source"] = {"title": candidate["title"], "url": candidate["url"]}
            return result
        except Exception as exc:  # noqa: BLE001
            notes.append(f"{candidate['url']}: {exc}")
    raise RuntimeError("Nessun file utilizzabile: " + "; ".join(notes)[:600])


# ---------------------------------------------------------------- abbinamento alle sedi

def tokens(name: str) -> frozenset[str]:
    text = re.sub(r"[^a-z0-9 ]+", " ", fold(name).replace("'", " "))
    return frozenset(w for w in text.split() if w not in STOP and (len(w) > 1 or w.isdigit()))


def seats_from_units(units: list[dict]) -> dict[str, set[str]]:
    seats: dict[str, set[str]] = {}
    for u in units:
        seats.setdefault(u["cf"], set()).add(u["ateneo"])
    return seats


def match(atenei: list[dict], seats: dict[str, set[str]]) -> tuple[dict, list[str]]:
    by_tokens: dict[frozenset, list[dict]] = {}
    for entry in atenei:
        by_tokens.setdefault(tokens(entry["name"]), []).append(entry)
    used: set[int] = set()
    by_cf: dict[str, dict] = {}
    unmatched: list[str] = []
    for cf, names in sorted(seats.items()):
        found = None
        for name in sorted(names):
            candidates = by_tokens.get(tokens(name), [])
            if len(candidates) == 1:
                found = candidates[0]
                break
        if found is None:
            loose = {}
            for name in names:
                tk = tokens(name)
                for key, entries in by_tokens.items():
                    if key and tk and (key <= tk or tk <= key):
                        for entry in entries:
                            loose[id(entry)] = entry
            if len(loose) == 1:
                found = next(iter(loose.values()))
        if found is not None and id(found) not in used:
            used.add(id(found))
            by_cf[cf] = {k: found[k] for k in ("name", "code", "ord", "assoc", "ric", "total")}
        elif any(UNIVERSITY_HINT.search(fold(n)) for n in names):
            unmatched.append(sorted(names)[0])
    return by_cf, sorted(unmatched)


# ---------------------------------------------------------------- integrazione con refresh.py

def age_days(date_text: str | None, now: str) -> int:
    try:
        return (dt.date.fromisoformat(now[:10]) - dt.date.fromisoformat(str(date_text)[:10])).days
    except ValueError:
        return 10**6


def update(previous: dict | None, units: list[dict], now: str, force: bool = False, fetcher=fetch_latest) -> dict:
    """Restituisce il blocco "staff" da salvare. Non solleva mai eccezioni per errori di rete."""
    prev = previous if isinstance(previous, dict) and previous.get("atenei") else None
    stale = force or prev is None or prev.get("status") != "ok" or age_days(prev.get("fetchedAt"), now) >= MAX_AGE_DAYS
    data = prev
    if stale:
        try:
            data = fetcher()
            data["status"], data["fetchedAt"] = "ok", now[:10]
            print(f"Personale: {len(data['atenei'])} atenei, anno {data['year']}")
        except Exception as exc:  # noqa: BLE001
            message = str(exc)[:500]
            print(f"Personale: non aggiornato ({message})")
            if prev is None:
                return {"status": "error", "error": message, "fetchedAt": now[:10]}
            data = {**prev, "status": "stale", "error": message}
    data = dict(data)
    data["byCf"], data["unmatched"] = match(data["atenei"], seats_from_units(units))
    data["nationalTotal"] = sum(e["total"] for e in data["atenei"])
    return data
