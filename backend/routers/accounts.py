"""Account connection routes: OAuth start/callback for YouTube (Google) and Meta (IG+FB)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import Account, User
from ..deps import get_current_user, get_db
from ..engines import analytics
from ..providers import social
from ..security import make_oauth_state, read_oauth_state

router = APIRouter(prefix="/api/accounts", tags=["accounts"])

STATE_COOKIE = "vm_oauth_state"


@router.get("")
def list_accounts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    accounts = db.scalars(select(Account).where(Account.user_id == user.id)).all()
    out = []
    for a in accounts:
        summary = analytics.account_summary(db, a)
        summary.update({"id": a.id, "status": a.status, "is_demo": a.is_demo})
        out.append(summary)
    return {"accounts": out, "capabilities": settings.capabilities()}


@router.get("/oauth/{provider}/start")
def oauth_start(provider: str, user: User = Depends(get_current_user)):
    if provider == "google":
        state = make_oauth_state(user.id, "google")
        url = social.youtube_oauth_url(state)
    elif provider == "meta":
        state = make_oauth_state(user.id, "meta")
        url = social.meta_oauth_url(state)
    else:
        raise HTTPException(404, "Unknown provider")
    resp = RedirectResponse(url)
    resp.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax", path="/")
    return resp


def _upsert_account(db: Session, user_id: int, platform: str, **fields) -> Account:
    acc = db.scalar(select(Account).where(Account.user_id == user_id, Account.platform == platform,
                                           Account.external_id == fields.get("external_id", "")))
    if not acc:
        acc = Account(user_id=user_id, platform=platform)
        db.add(acc)
    for k, v in fields.items():
        setattr(acc, k, v)
    db.flush()
    return acc


@router.get("/oauth/{provider}/callback")
def oauth_callback(provider: str, request: Request, code: str = "", state: str = "",
                   error: str = "", error_description: str = "", db: Session = Depends(get_db)):
    if error:
        return RedirectResponse(f"/?connect_error={error}:{error_description}")
    st = read_oauth_state(state or request.cookies.get(STATE_COOKIE, ""))
    if not st:
        raise HTTPException(400, "Invalid or expired OAuth state — start the connect flow again.")
    user_id = st["uid"]

    if provider == "google":
        tok = social.google_exchange_code(code)
        ch = social.youtube_channel(tok["access_token"])
        _upsert_account(
            db, user_id, "youtube",
            external_id=ch["external_id"], handle=ch["handle"], display_name=ch["title"],
            access_token=tok["access_token"], refresh_token=tok["refresh_token"],
            token_expiry=tok["expires_at"], scopes=tok["scopes"], status="connected",
            meta_json=json.dumps({"uploads_playlist": ch["uploads_playlist"], "subscribers": ch["subscribers"]}),
        )
        db.commit()
        return RedirectResponse("/?connected=youtube")

    if provider == "meta":
        tok = social.meta_exchange_code(code)
        pages = social.meta_list_pages(tok["access_token"])
        connected = []
        for p in pages:
            page_token = p.get("access_token") or tok["access_token"]
            page_id = p["id"]
            ig = p.get("instagram_business_account")
            _upsert_account(
                db, user_id, "facebook",
                external_id=page_id, handle=p.get("name", ""), display_name=p.get("name", ""),
                access_token=page_token, status="connected",
                meta_json=json.dumps({"page_id": page_id, "page_name": p.get("name", "")}),
            )
            connected.append("facebook")
            if ig:
                _upsert_account(
                    db, user_id, "instagram",
                    external_id=ig["id"], handle=ig.get("username", ""), display_name=ig.get("name", ig.get("username", "")),
                    access_token=page_token, status="connected",
                    meta_json=json.dumps({"ig_user_id": ig["id"], "page_id": page_id, "page_name": p.get("name", "")}),
                )
                connected.append("instagram")
        db.commit()
        return RedirectResponse("/?connected=" + ",".join(connected))

    raise HTTPException(404, "Unknown provider")


@router.post("/{account_id}/sync")
def sync_one(account_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acc = db.get(Account, account_id)
    if not acc or acc.user_id != user.id:
        raise HTTPException(404, "Account not found")
    try:
        return analytics.sync_account(db, acc)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Sync failed: {e}")


@router.delete("/{account_id}")
def delete_account(account_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acc = db.get(Account, account_id)
    if not acc or acc.user_id != user.id:
        raise HTTPException(404, "Account not found")
    db.delete(acc)
    db.commit()
    return {"ok": True}
