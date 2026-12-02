"""Compile a reader packet from explicitly reviewed fictional clauses."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
DIGEST = re.compile(r"[0-9a-f]{64}")
MAX_FILE = 2_000_000
MAX_SOURCE = 100_000
MAX_REVIEWS = 1000
MAX_TEXT = 10_000


def exact(value, keys, where):
    if type(value) is not dict or set(value) != set(keys.split()):
        raise ValueError(f"{where}: missing or unexpected fields")


def array(value, minimum, maximum, where):
    if type(value) is not list or not minimum <= len(value) <= maximum:
        raise ValueError(f"{where}: expected list of length {minimum}–{maximum}")
    return value


def token(value, regex, where):
    if type(value) is not str or not regex.fullmatch(value):
        raise ValueError(f"{where}: invalid identifier or digest")
    return value


def content(value, maximum, where):
    if type(value) is not str or not value.strip() or len(value) > maximum:
        raise ValueError(f"{where}: expected nonempty text of at most {maximum} codepoints")
    if any(ord(c) < 32 and c not in "\t\r\n" or 0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise ValueError(f"{where}: unsupported control character or surrogate")
    return value


def span(start, end, where):
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= MAX_SOURCE:
        raise ValueError(f"{where}: invalid codepoint span")


def hash_text(value):
    return sha256(value.encode("utf-8")).hexdigest()


def parse(payload):
    exact(payload, "version sources reviews", "request")
    if type(payload["version"]) is not int or payload["version"] != 1:
        raise ValueError("request: expected integer version 1")
    sources = {}
    for i, source in enumerate(array(payload["sources"],1,1000,"sources")):
        loc = f"sources[{i}]"
        exact(source, "id revision text", loc)
        ident = token(source["id"], ID, loc + ".id")
        if ident in sources:
            raise ValueError(f"{loc}: duplicate source ID")
        token(source["revision"], ID, loc + ".revision")
        content(source["text"], MAX_SOURCE, loc + ".text")
        sources[ident] = (source, hash_text(source["text"]))
    seen = set()
    for i, review in enumerate(array(payload["reviews"],1,MAX_REVIEWS,"reviews")):
        loc = f"reviews[{i}]"
        exact(review, "id source_id expected_revision expected_source_sha256 start end quote explanation examples", loc)
        ident = token(review["id"], ID, loc + ".id")
        if ident in seen:
            raise ValueError(f"{loc}: duplicate review ID")
        seen.add(ident)
        token(review["source_id"], ID, loc + ".source_id")
        token(review["expected_revision"], ID, loc + ".expected_revision")
        token(review["expected_source_sha256"], DIGEST, loc + ".expected_source_sha256")
        span(review["start"], review["end"], loc)
        quote = content(review["quote"], MAX_TEXT, loc + ".quote")
        if len(quote) != review["end"] - review["start"]:
            raise ValueError(f"{loc}: reviewed quote length must match the reviewed span")
        content(review["explanation"], MAX_TEXT, loc + ".explanation")
        example_ids = set()
        for j, example in enumerate(array(review["examples"],0,30,loc+".examples")):
            at = f"{loc}.examples[{j}]"
            exact(example, "id text", at)
            item = token(example["id"], ID, at + ".id")
            if item in example_ids:
                raise ValueError(f"{at}: duplicate example ID within review")
            example_ids.add(item)
            content(example["text"], MAX_TEXT, at+".text")
    return sources


def compile_packet(payload):
    """Return packet and review diagnostics; invalid input raises ValueError."""
    sources = parse(payload)
    clauses, issues = [], []
    for review in payload["reviews"]:
        ident, source_id = review["id"], review["source_id"]
        start, end = review["start"], review["end"]
        if source_id not in sources:
            issues.append({"id":ident,"source_id":source_id,"codes":["MISSING_SOURCE"]})
            continue
        source, actual_hash = sources[source_id]
        codes = []
        if review["expected_revision"] != source["revision"]:
            codes.append("REVISION_CHANGED")
        if review["expected_source_sha256"] != actual_hash:
            codes.append("SOURCE_BYTES_CHANGED")
        if end > len(source["text"]):
            codes.append("ANCHOR_OUTSIDE_SOURCE")
        elif review["quote"] != source["text"][start:end]:
            codes.append("QUOTE_CHANGED_AT_ANCHOR")
        if codes:
            issues.append({"id":ident,"source_id":source_id,"codes":codes,
                           "actual_revision":source["revision"],"actual_source_sha256":actual_hash})
            continue
        clauses.append({"id":ident,
                        "original":{"kind":"original-clause","source_id":source_id,
                                    "revision":source["revision"],"source_sha256":actual_hash,
                                    "start":start,"end":end,"quote":source["text"][start:end]},
                        "explanation":{"kind":"reviewed-explanation","text":review["explanation"]},
                        "examples":[{"kind":"illustrative-example","id":ex["id"],"text":ex["text"]}
                                    for ex in review["examples"]]})
    return {"version":1,"status":"REVIEW" if issues else "PASS","clauses":clauses,"issues":issues}


def _pairs(items):
    result = {}
    for key,value in items:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("non-JSON constant")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case")
    args = parser.parse_args(argv)
    try:
        with Path(args.case).open("rb") as handle:
            raw = handle.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise ValueError("input exceeds 2,000,000 bytes")
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        result = compile_packet(doc)
    except (OSError, ValueError, RecursionError) as error:
        print(f"clause-reading-packet: {error}", file=sys.stderr)
        return 2
    output = json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False)
    sys.stdout.buffer.write((output + "\n").encode("utf-8"))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
