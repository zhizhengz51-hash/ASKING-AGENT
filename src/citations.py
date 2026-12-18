"""核对引用编号和数字出处。语义是否得到原文支持仍需读者核实。"""

import re
import unicodedata

_GROUP = re.compile(r"[\[【［][ \t]*资料([^\]】］\r\n]{1,240})[\]】］]")
_CITE = re.compile(r"\[资料(\d{1,9})\]")
_NUMBER = r"(?:\d{1,30}(?:\.\d{1,20})?|[零〇一二两三四五六七八九十百千万亿]{1,20})"
_VALUE = re.compile(
    rf"(?:\d{{4}}[-/.]\d{{1,2}}[-/.]\d{{1,2}}|\d{{4}}年\d{{1,2}}月\d{{1,2}}日"
    rf"|(?:百分之|千分之){_NUMBER}|¥{_NUMBER}[万亿]?元?"
    rf"|{_NUMBER}(?:%|‰|亿元|万元|元|万|亿|年|个月|月|个?工作日|日历天|日|天|周|小时|分钟|条))"
)


def normalize_citations(answer: str) -> str:
    def expand(match):
        ids = []
        for item in re.split(r"[,，、;；]", match[1]):
            span = re.fullmatch(r"\s*(?:资料\s*)?(\d{1,9})(?:\s*[-–—~～至]\s*(?:资料\s*)?(\d{1,9}))?\s*", item)
            if not span:
                return match[0]
            start, end = int(span[1]), int(span[2] or span[1])
            if start > end or len(ids) + end - start >= 100:
                return match[0]
            ids.extend(range(start, end + 1))
        return "".join(f"[资料{n}]" for n in ids)

    return _GROUP.sub(expand, answer)


def check_citations(answer: str, source_count: int) -> dict:
    answer = normalize_citations(answer)
    ids = sorted(set(map(int, _CITE.findall(answer))))
    invalid = [n for n in ids if not 1 <= n <= source_count]
    malformed = re.search(r"[\[【［]\s*资料", _CITE.sub("", answer))
    return {"cited_ids": ids, "invalid_ids": invalid,
            "citation_ok": bool(ids) and not invalid and not malformed}


def _values(text):
    plain = unicodedata.normalize("NFKC", text)
    plain = re.sub(r"[\s*\\$]|(?<=\d),(?=\d{3}(?!\d))", "", plain)
    return set(_VALUE.findall(plain))


def grounded(answer: str, sources: list[dict]) -> bool:
    """逐段核对引用和带单位的数字，不能用其他段落的引文补证。"""
    if not answer.strip():
        return False
    for paragraph in answer.splitlines():
        if not paragraph.strip():
            continue
        check = check_citations(paragraph, len(sources))
        body = _CITE.sub("", normalize_citations(paragraph))
        if not check["citation_ok"] or not re.search(r"\w", body):
            return False
        evidence = [(sources[i - 1].get("content") or "").strip() for i in check["cited_ids"]]
        if not all(evidence) or not _values(body) <= set().union(*map(_values, evidence)):
            return False
    return True
