"""Role checks for the two logins (driver, control_room) plus admin.

AUTH_MODE=dev      -> trusts the X-Role header. Fast for the hackathon; never deploy publicly like this.
AUTH_MODE=firebase -> verifies the Firebase ID token in 'Authorization: Bearer <token>'
                      and reads the custom claim 'role' set by an admin.
"""
from fastapi import Header, HTTPException

from . import config

_firebase_ready = False


def _verify_firebase(token: str) -> str:
    global _firebase_ready
    import firebase_admin
    from firebase_admin import auth as fb_auth
    if not _firebase_ready:
        firebase_admin.initialize_app()  # uses GOOGLE_APPLICATION_CREDENTIALS
        _firebase_ready = True
    claims = fb_auth.verify_id_token(token)
    return claims.get("role", "")


def require_role(*allowed: str):
    def checker(authorization: str = Header(default=""), x_role: str = Header(default="")) -> str:
        if config.AUTH_MODE == "firebase":
            if not authorization.startswith("Bearer "):
                raise HTTPException(401, "Missing login token")
            try:
                role = _verify_firebase(authorization.removeprefix("Bearer "))
            except Exception:
                raise HTTPException(401, "Invalid login token")
        else:
            role = x_role
        if role not in allowed:
            raise HTTPException(403, f"Role '{role or 'none'}' cannot do this")
        return role
    return checker
