from uuid import UUID
from fastapi import APIRouter,Depends,UploadFile,HTTPException
from sqlalchemy import select,delete
from sqlalchemy.orm import Session
from pydantic import BaseModel,Field,ConfigDict

from app.core.permissions import require_roles,tenant_audit
from app.database.session import get_db
from app.models import schema as m
from app.agents import knowledge
from app.routers.workspaces import lock_org

router=APIRouter(tags=["fictional policies"])
admin=require_roles("organisation_admin")
staff=require_roles("organisation_admin","fraud_analyst")
D,K=m.KnowledgeDocument,m.KnowledgeChunk
LIMIT=65536


class Question(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    question:str=Field(min_length=2,max_length=400)


def get_document(db,org,key):
    doc=db.scalar(select(D).where(D.organisation_id==org,D.id==key).with_for_update())
    if not doc:
        raise HTTPException(404,"Policy unavailable")
    return doc


def metadata(doc):
    return dict(id=doc.id,title=doc.title,state=doc.state)


@router.get("/knowledge/documents")
def documents(scope=Depends(staff),db:Session=Depends(get_db)):
    q=select(D).where(D.organisation_id==scope.organisation.id)
    if scope.membership.role!="organisation_admin":
        q=q.where(D.state=="approved")
    return [metadata(d) for d in db.scalars(q.order_by(D.title,D.id))]


@router.get("/knowledge/documents/{key}")
def preview(key:UUID,scope=Depends(staff),db:Session=Depends(get_db)):
    org=scope.organisation.id
    doc=get_document(db,org,key)
    if doc.state!="approved" and scope.membership.role!="organisation_admin":
        raise HTTPException(404,"Policy unavailable")
    rows=db.scalars(select(K).where(K.organisation_id==org,K.document_id==key))
    return {**metadata(doc),"chunks":[{"id":k.id,"text":k.text} for k in sorted(rows,key=lambda r:r.embedding.get("_order",0))]}


def store(file,scope,db,key=None):
    name=(file.filename or "").strip()
    if not name.lower().endswith(".txt") or file.content_type!="text/plain" or len(name)>100:
        raise HTTPException(415,"Upload a UTF-8 plain text .txt policy")
    raw=file.file.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise HTTPException(413,"Policy limit is 64 KiB")
    try:
        text=raw.decode("utf-8-sig").strip()
    except UnicodeDecodeError:
        raise HTTPException(422,"Use UTF-8 text") from None
    if not text or any(not c.isprintable() and c not in "\r\n\t" for c in text):
        raise HTTPException(422,"Provide nonempty plain text")
    if not name.isprintable() or knowledge.unsafe(name+" "+text) or "/" in name or chr(92) in name:
        raise HTTPException(422,"Remove instructions, links, markup or sensitive content")
    parts=list(knowledge.chunks(text))
    if len(parts)>256:
        raise HTTPException(413,"Use at most 256 text passages")
    org=lock_org(db,scope).id
    if key:
        doc=get_document(db,org,key)
        db.execute(delete(K).where(K.organisation_id==org,K.document_id==key))
    else:
        doc=D(organisation_id=org,source="fictional text upload")
        db.add(doc)
    doc.title=name
    doc.state="pending"
    db.flush()
    for i,part in enumerate(parts):
        db.add(K(organisation_id=org,document_id=doc.id,text=part,
                 embedding={**knowledge.embedding(part),"_order":i}))
    tenant_audit(db,scope,"knowledge.replaced" if key else "knowledge.uploaded",doc.id)
    result=metadata(doc)
    db.commit()
    return result


@router.post("/knowledge/documents",status_code=201)
def upload(file:UploadFile,scope=Depends(admin),db:Session=Depends(get_db)):
    return store(file,scope,db)


@router.put("/knowledge/documents/{key}")
def replace(key:UUID,file:UploadFile,scope=Depends(admin),db:Session=Depends(get_db)):
    return store(file,scope,db,key)


@router.post("/knowledge/documents/{key}/approve")
def approve(key:UUID,reviewed_chunk:UUID,scope=Depends(admin),db:Session=Depends(get_db)):
    org=lock_org(db,scope).id
    doc=get_document(db,org,key)
    if not db.scalar(select(K.id).where(K.organisation_id==org,K.document_id==key,K.id==reviewed_chunk)):
        raise HTTPException(409,"Policy changed. Review the current version first.")
    doc.state="approved"
    tenant_audit(db,scope,"knowledge.approved",key)
    db.commit()
    return {"approved":True}


@router.delete("/knowledge/documents/{key}")
def remove(key:UUID,scope=Depends(admin),db:Session=Depends(get_db)):
    org=lock_org(db,scope).id
    doc=get_document(db,org,key)
    db.execute(delete(K).where(K.organisation_id==org,K.document_id==key))
    db.delete(doc)
    tenant_audit(db,scope,"knowledge.removed",key)
    db.commit()
    return {"removed":True}


@router.post("/ai/chat")
def chat(data:Question,scope=Depends(staff),db:Session=Depends(get_db)):
    return knowledge.answer(db,scope.organisation.id,data.question)
