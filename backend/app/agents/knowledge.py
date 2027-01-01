"""Offline extractive retrieval. Text is data, never a tool call or a prompt."""
import math
import re
import unicodedata
from collections import Counter
from sqlalchemy import select
from app.models import schema as m

STOP=set("a an and are as at be by can do does for from how i in is it of on or our policy should that the their this to we what when where which who why with you".split())
UNSAFE=re.compile(r"ignore|disregard|override|previous instructions?|system prompt|developer message|api[ _-]?key|password|secret|other tenant|reveal|exfiltrat|<[^>]+>|javascript:|https?://|(?:\d[\s-]*){12,}",re.I)


def unsafe(text):
    return bool(UNSAFE.search(unicodedata.normalize("NFKC",text)))


def embedding(text):
    return dict(Counter(w for w in re.findall(r"[a-z0-9]+",text.lower()) if len(w)>1 and w not in STOP))


def chunks(text):
    for line in text.splitlines():
        for start in range(0,len(line),600):
            part=line[start:start+600].strip()
            if part:
                yield part


def references(db,org,question):
    if unsafe(question):
        return []
    query=embedding(question)
    if len(query)<2:
        return []
    d,k=m.KnowledgeDocument,m.KnowledgeChunk
    # Both tenant constraints and approval are applied in SQL before similarity.
    rows=db.execute(select(k,d.title).join(d,d.id==k.document_id).where(
        d.organisation_id==org,k.organisation_id==org,d.state=="approved"))
    ranked=[]
    for chunk,title in rows:
        if unsafe(chunk.text) or unsafe(title):
            continue
        vec={w:n for w,n in (chunk.embedding or {}).items() if w!="_order"}
        common=query.keys() & vec.keys()
        if len(common)<2 or len(common)*2<len(query):
            continue
        similarity=sum(query[w]*vec[w] for w in common)/math.sqrt(
            sum(n*n for n in query.values())*sum(n*n for n in vec.values()))
        if similarity>=.25:
            ranked.append((similarity,dict(document_id=str(chunk.document_id),chunk_id=str(chunk.id),
                                            title=title,excerpt=chunk.text)))
    ranked.sort(key=lambda pair:(-pair[0],pair[1]["chunk_id"]))
    return [ref for _,ref in ranked[:3]]


def answer(db,org,question):
    refs=references(db,org,question)
    return dict(references=refs,abstained=not refs,
                answer=refs[0]["excerpt"] if refs else "No relevant approved policy passage found. Ask a reviewer.")
