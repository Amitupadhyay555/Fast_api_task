from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl
from sqlalchemy import Column, Integer, String, DateTime, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from datetime import datetime, timedelta
import random
import string

DATABASE_URL = "sqlite:///./shortener.db"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

class URL(Base):
    __tablename__ = "urls"
    id = Column(Integer, primary_key=True)
    original_url = Column(String, index=True)
    short_code = Column(String, unique=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    redirect_count = Column(Integer, default=0)
    last_accessed = Column(DateTime, nullable=True)

Base.metadata.create_all(bind=engine)

app = FastAPI(title="URL Shortener")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class ShortenRequest(BaseModel):
    url: HttpUrl
    custom_alias: str | None = None
    expires_in_seconds: int | None = None

def generate_code(length: int = 6):
    chars = string.ascii_letters + string.digits
    return "".join(random.choice(chars) for _ in range(length))

@app.post("/shorten")
def shorten_url(request: ShortenRequest, db: Session = Depends(get_db)):
    existing = db.query(URL).filter(URL.original_url == request.url).first()
    if existing:
        return {"short_code": existing.short_code}

    if request.custom_alias:
        if db.query(URL).filter(URL.short_code == request.custom_alias).first():
            raise HTTPException(status_code=400, detail="Alias already exists")
        short_code = request.custom_alias
    else:
        short_code = generate_code()
        while db.query(URL).filter(URL.short_code == short_code).first():
            short_code = generate_code()

    expires_at = None
    if request.expires_in_seconds:
        expires_at = datetime.utcnow() + timedelta(seconds=request.expires_in_seconds)

    url = URL(
        original_url=request.url,
        short_code=short_code,
        expires_at=expires_at
    )
    db.add(url)
    db.commit()

    return {"short_code": short_code}

@app.get("/{code}")
def redirect_url(code: str, db: Session = Depends(get_db)):
    url = db.query(URL).filter(URL.short_code == code).first()
    if not url:
        raise HTTPException(status_code=404, detail="URL not found")

    if url.expires_at and url.expires_at < datetime.utcnow():
        raise HTTPException(status_code=410, detail="URL expired")

    url.redirect_count += 1
    url.last_accessed = datetime.utcnow()
    db.commit()

    return RedirectResponse(url.original_url)

@app.get("/stats/{code}")
def get_stats(code: str, db: Session = Depends(get_db)):
    url = db.query(URL).filter(URL.short_code == code).first()
    if not url:
        raise HTTPException(status_code=404, detail="URL not found")

    return {
        "original_url": url.original_url,
        "created_at": url.created_at,
        "redirect_count": url.redirect_count,
        "last_accessed": url.last_accessed,
        "expires_at": url.expires_at
    }
