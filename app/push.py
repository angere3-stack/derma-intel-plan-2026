"""아이폰 알림(웹 푸시). 내용은 아이폰만 풀 수 있게 암호로 잠가 보낸다 (RFC 8291, RFC 8292)."""
import base64
import json
import os
import time
from urllib.parse import urlsplit

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import db

SERVERS = ("push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
raw = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
point = lambda k: k.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def secret():
    """이 서버의 알림 열쇠. 처음 한 번 만들고 맥미니에만 둔다"""
    f = db.DATA / "push-key.pem"
    if not f.exists():
        k = ec.generate_private_key(ec.SECP256R1())
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return serialization.load_pem_private_key(f.read_bytes(), None)


def public_key(): return b64(point(secret().public_key()))
def allowed(url):
    u = urlsplit(url)
    return u.scheme == "https" and any(u.hostname == s or (u.hostname or "").endswith("." + s) for s in SERVERS)


def encrypt(data, client, auth, salt=None, mine=None):
    client, auth, salt = raw(client), raw(auth), salt or os.urandom(16)
    mine = mine or ec.generate_private_key(ec.SECP256R1())
    pub = point(mine.public_key())
    shared = mine.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), client))
    hkdf = lambda n, s, info, k: HKDF(hashes.SHA256(), n, s, info).derive(k)
    ikm = hkdf(32, auth, b"WebPush: info\0" + client + pub, shared)
    body = AESGCM(hkdf(16, salt, b"Content-Encoding: aes128gcm\0", ikm)).encrypt(hkdf(12, salt, b"Content-Encoding: nonce\0", ikm), data + b"\x02", None)
    return salt + (4096).to_bytes(4, "big") + bytes([len(pub)]) + pub + body


def token(url, contact):
    """알림 서버에 내는 신분증 (12시간짜리)"""
    u, k = urlsplit(url), secret()
    part = ".".join(b64(json.dumps(d, separators=(",", ":")).encode()) for d in ({"typ": "JWT", "alg": "ES256"}, {"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 43200, "sub": contact}))
    r, s = decode_dss_signature(k.sign(part.encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={part}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={public_key()}"


def send(title, body, tab="지금", admin=False, email=None):
    """등록된 아이폰에 보낸다. 돌려주는 값: (보낸 수, 실패 이유)"""
    sent, why = 0, ""
    contact = db.get("주소") or "https://localhost"
    data = json.dumps({"title": title, "body": body, "tab": tab}, ensure_ascii=False).encode()
    for d in db.rows("SELECT p.*, u.권한 FROM 아이폰 p JOIN 사용자 u USING(이메일) WHERE u.상태='허용'"):
        if admin and d["권한"] != "관리" or email and d["이메일"] != email: continue
        try:
            r = requests.post(d["주소"], data=encrypt(data, d["공개키"], d["비밀값"]), timeout=15, allow_redirects=False,
                              headers={"Authorization": token(d["주소"], contact), "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": "43200", "Urgency": "normal"})
        except requests.RequestException as e:
            why = f"알림 서버에 연결하지 못했습니다 ({type(e).__name__})"
            continue
        if r.ok: sent += 1
        elif r.status_code in (404, 410): db.run("DELETE FROM 아이폰 WHERE 번호=?", d["번호"]); why = "아이폰에서 알림이 꺼져 등록을 지웠습니다"
        else: why = f"알림 서버가 거부했습니다 ({r.status_code} {r.text[:80]})"
    return sent, why
