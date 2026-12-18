import json
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import db
from encoder import encode, np


# Keep custom phrases in the local data directory, outside version control.
def aliases():
    path = db.HOME / "aliases.json"
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}


def norm(s):
    return (
        re.sub(r"[^\w]+", "", unicodedata.normalize("NFKC", s).lower())
        .replace("帐号", "账户")
        .replace("账号", "账户")
    )


def grams(s):
    return set(s[i : i + 2] for i in range(len(s) - 1)) if len(s) > 1 else set(s)


def documents():
    return db.read(
        "SELECT d.*,count(o.id) total FROM kb_document d LEFT JOIN kb_operation o ON d.id=o.doc GROUP BY d.id ORDER BY created"
    )


@lru_cache(4000)
def ocr_text(path):
    return norm(path.read_text(encoding="utf8"))


def load(scope=""):
    rows = db.read(
        "SELECT o.*,d.category,d.name,d.version FROM kb_operation o JOIN kb_document d ON d.id=o.doc WHERE d.active=1"
        + (" AND d.id=%s" if scope else ""),
        (scope,) if scope else (),
    )
    for r in rows:
        r.update(json.loads(r.pop("meta")))
        r["vec"] = np.frombuffer(r.pop("embedding"), np.float32)
        r["kind"] = "PDF" if r["name"].lower().endswith(".pdf") else "PPT"
    return rows


def brief(r):
    return {
        k: v
        for k, v in r.items()
        if k not in ["vec", "steps", "images", "warnings", "intro"]
    }


def key(r):
    return (r["category"], r["title"], tuple(r["menu"]))


def detail(r, rows):
    copies = [brief(t) for t in rows if t["id"] != r["id"] and key(t) == key(r)]
    data = {k: v for k, v in r.items() if k != "vec"}
    return dict(**data, sources=copies)


def get(id):
    rows = load()
    return next((detail(t, rows) for t in rows if t["id"] == id), None)


def search(query, scope=""):
    q = norm(query[:180])
    none = dict(state="none", results=[])
    if len(q) < 2:
        return none
    rows = load(scope)
    if not rows:
        return none
    exact_names = {r["title"] for r in rows if norm(r["title"]) == q}
    synonyms = aliases()
    intent = list(exact_names) or [
        r["title"]
        for r in rows
        if any(norm(a) and norm(a) in q for a in synonyms.get(r["title"], []))
    ]
    tokens = grams(q)
    v = encode([query[:160]])[0]
    ranked = []
    for r in rows:
        name = r["title"]
        t = norm(name)
        exact = t == q or len(t) >= 3 and t in q
        alias = name in intent
        words = grams(t)
        overlap = len(words & tokens)
        ratio = SequenceMatcher(None, t, q).ratio()
        body = max(
            (len(tokens & grams(norm(x))) for x in [r["intro"], *r["steps"]]), default=0
        )
        screen = 0
        for pic in r["images"]:
            p = db.HOME / "files" / r["doc"] / Path(pic).with_suffix(".ocr")
            if p.exists():
                txt = ocr_text(p)
                if len(q) >= 3 and q in txt:
                    screen = 1
        sim = float(r["vec"] @ v)
        score = (
            sim * 2.6
            + ratio * 0.58
            + overlap / max(1, len(words)) * 0.74
            + min(4, body) * 0.065
            + screen * 0.38
        )
        score += (
            2.7 * exact + 1.45 * alias + 0.06 * (r["kind"] == "PDF") + 1.2 * (q == t)
        )
        routed = name in intent
        if routed:
            score += 6 - intent.index(name) * 0.4
        if r["menu"] and r["menu"][0] in q:
            score += 0.64
        strong = (
            exact
            or alias
            or routed
            or ratio > 0.76
            or (overlap >= 2 and (overlap / max(len(tokens), 1) > 0.28 or sim > 0.685))
            or (sim > 0.75 and body >= 2)
        )
        plausible = (
            strong
            or screen
            or (overlap > 0 and sim > 0.595)
            or (body >= 2 and sim > 0.62)
            or sim > 0.73
        )
        if plausible:
            ranked.append((score, r, strong))
    ranked.sort(key=lambda x: -x[0])
    unique = {}
    for s, r, ok in ranked:
        unique.setdefault(key(r), (s, r, ok))
    ranked = list(unique.values())
    if not ranked:
        return none
    score, best, ok = ranked[0]
    if intent and best["title"] not in intent:
        return none
    choices = [
        r
        for s, r, o in ranked
        if (r["title"] in intent if intent else s > score - 0.29)
    ]
    if any(
        word in q
        for word in (
            "多少钱",
            "收费",
            "年费",
            "手续费",
            "多少天",
            "多久",
            "几个工作日",
            "几天",
            "几小时",
            "多长时间",
        )
    ):
        content = best["intro"] + "".join(best["steps"])
        pattern = (
            r"收费|费用|手续费|年费|\d+元"
            if re.search("钱|费", q)
            else r"\d+\s*(?:个工作日|天|小时|分钟)|当日生效|次日生效"
        )
        if not re.search(pattern, content):
            return none
    if (
        len(choices) > 1
        and len(intent) == 1
        and sum(bool(r["menu"] and norm(r["menu"][0]) in q) for r in choices) == 1
    ):
        choices = [best]
    if not ok and len(q) > 3 and not any(s > 2.23 for s, _, _ in ranked):
        return none
    ambiguous = len(choices) > 1 or not ok
    results = [brief(r) for _, r, _ in ranked[:6]]
    if ambiguous:
        return dict(
            state="clarify",
            results=[brief(r) for r in choices[:5]]
            if len(choices) > 1
            else results[:3],
        )
    return dict(state="answer", item=detail(best, rows), results=results[1:])
