#!/usr/bin/env python3

import base64
import hashlib
import os
import re
import struct
import sys
import time
import unicodedata
from pathlib import Path

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


ENC_FILE = "vxm.enc"
_SOURCE_KEY = 0x6D
_SOURCE_DATA = bytes([5,25,25,29,30,87,66,66,27,4,8,25,0,4,25,27,67,4,9,67,27,3,66,27,4,8,25,0,4,25,27,67,0,94,24])

VXM_MAGIC = b"VXMENC3\x00"
VXM_AAD_PREFIX = b"VietMiTV/VXMENC3"
VXM_KEY_ID = 1
VXM_K = [
    bytes([0x85, 0x05, 0x75, 0x40, 0xE5, 0x2E, 0xD3, 0xF2]),
    bytes([0x57, 0xD8, 0xC3, 0x3E, 0x7F, 0x13, 0x1C, 0xE3]),
    bytes([0x4A, 0xBE, 0xB2, 0x89, 0x9C, 0x8E, 0x21, 0x63]),
    bytes([0x77, 0x06, 0xC3, 0x70, 0xD7, 0xCD, 0x71, 0x44]),
]
VXM_M = [0x5A, 0xA7, 0x3C, 0xD1]


def source_url() -> str:
    value = bytes(b ^ _SOURCE_KEY for b in _SOURCE_DATA).decode("utf-8")
    if not value.startswith(("https://", "http://")):
        raise RuntimeError("Nguồn playlist không hợp lệ")
    return value


def load_private_key():
    raw = os.environ.get("VXMENC3_PRIVATE_KEY_B64", "").strip()
    if not raw:
        raise RuntimeError("Thiếu GitHub Secret VXMENC3_PRIVATE_KEY_B64")

    try:
        der = base64.b64decode(raw, validate=True)
        key = serialization.load_der_private_key(der, password=None)
    except Exception as exc:
        raise RuntimeError("VXMENC3 private key không hợp lệ") from exc

    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise RuntimeError("VXMENC3 private key không phải EC")
    if key.curve.name != "secp256r1":
        raise RuntimeError("VXMENC3 private key phải dùng P-256")

    return key


def derive_key(salt: bytes) -> bytes:
    seed = bytes(v ^ VXM_M[i] for i, part in enumerate(VXM_K) for v in part)
    key = hashlib.sha256(seed + salt).digest()

    for _ in range(60000):
        key = hashlib.sha256(key + salt).digest()

    return key


def build_aad(counter: int, key_id: int, created_at: int, salt: bytes, iv: bytes) -> bytes:
    return (
        VXM_AAD_PREFIX
        + struct.pack(">QIQ", counter, key_id, created_at)
        + salt
        + iv
    )


LOGO_BASE = "https://raw.githubusercontent.com/vietng228/m3u/main/logos/"
LOGO_FILES = {
    "VTV1": "vtv1hd",
    "VTV2": "vtv2hd",
    "VTV3": "vtv3hd",
    "VTV4": "vtv4hd",
    "VTV5": "vtv5hd",
    "VTV5 Tây Nam Bộ": "vtv5hdtnb",
    "VTV5 Tây Nguyên": "vtv5hdtn",
    "VTV6": "vtv6hd",
    "VTV7": "vtv7hd",
    "VTV8": "vtv8hd",
    "VTV9": "vtv9hd",
    "VTV10": "vtv10",
    "ANTV HD": "antv-hd",
    "QPVN HD": "qpvn-hd",
    "HTV1": "htv1",
    "HTV2": "htv2hd",
    "HTV3": "htv3",
    "HTV7": "htv7hd",
    "HTV9": "htv9hd",
    "HTV Thể Thao": "htvthethaohd",
    "HTVC Du Lịch và Cuộc Sống": "htvcdulichhd",
    "HTVC Gia Đình": "htvcgiadinhhd",
    "HTVC Phim": "htvcphimhd",
    "HTVC Phụ Nữ": "htvcphunuhd",
    "HTVC Thuần Việt": "htvcthuanviet",
    "HTVC Plus": "htvcplushd",
    "Vĩnh Long 1": "thvl1hd",
    "Vĩnh Long 2": "thvl2hd",
    "Vĩnh Long 3": "thvl3hd",
    "Vĩnh Long 4": "thvl4hd",
    "Vĩnh Long 5": "thvl5hd",
    "Cần Thơ 1": "cantho1",
    "Cần Thơ 2": "cantho2",
    "Cần Thơ 3": "cantho3",
    "An Giang 1": "angiang1",
    "An Giang 2": "angiang2",
    "An Giang 3": "angiang3",
    "Cà Mau": "camau",
    "Đồng Nai 1": "dongnai1",
    "Đồng Nai 2": "dongnai2",
    "Đồng Tháp 1": "dongthap",
    "Đồng Tháp 2": "dongthap2",
    "Lâm Đồng 1": "lamdong1",
    "TH Lâm Đồng 2": "lamdong2",
    "Tây Ninh": "tayninhtv",
    "Đà Nẵng 1": "danang1",
    "Đà Nẵng 2": "danang2",
    "Đắk Lắk": "daklak",
    "Gia Lai": "gialai",
    "Thừa Thiên Huế": "hue",
    "Khánh Hòa": "khanhhoa",
    "Khánh Hòa 1": "khanhhoa1",
    "Quảng Ngãi": "quangngai",
    "Quảng Trị": "quangtri",
    "Hà Nội 1": "hanoi1",
    "Hà Nội 2": "hanoi2",
    "Bắc Ninh": "bacninh",
    "Cao Bằng": "caobang",
    "Điện Biên": "dienbien",
    "Hà Tĩnh": "hatinh",
    "Hải Phòng": "haiphong",
    "Hải Phòng 3": "haiphong3",
    "Hưng Yên": "hungyen",
    "Lai Châu": "laichau",
    "Lạng Sơn": "langson",
    "Lào Cai": "laocai",
    "Ninh Bình": "ninhbinh",
    "Nghệ An": "nghean",
    "Phú Thọ": "phutho",
    "Quảng Ninh 1": "quangninh1",
    "Quảng Ninh 3": "quangninh3",
    "Sơn La": "sonla",
    "Thanh Hóa": "thanhhoa",
    "Tuyên Quang": "tuyenquang",
    "Thái Nguyên": "thainguyen",
    "ANTV": "antv-hd",
    "QPVN": "qpvn-hd",
    "HTV2 - Vie Channel": "htv2hd",
    "Huế": "hue",
    "Lâm Đồng 2": "lamdong2",
    "Quảng Ngãi 1": "quangngai",
}


def logo_key(name: str) -> str:
    name = unicodedata.normalize("NFD", name)
    name = "".join(c for c in name if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9+]+", "", name)


LOGO_BY_KEY = {logo_key(n): f for n, f in LOGO_FILES.items()}


def apply_logos(text: str) -> str:
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if not line.startswith("#EXTINF:") or "," not in line:
            continue
        file = LOGO_BY_KEY.get(logo_key(line.rsplit(",", 1)[1]))
        if not file:
            continue
        url = f'tvg-logo="{LOGO_BASE}{file}.png"'
        if "tvg-logo=" in line:
            lines[i] = re.sub(r'tvg-logo="[^"]*"', lambda _: url, line, count=1)
        else:
            lines[i] = line.replace("#EXTINF:-1", "#EXTINF:-1 " + url, 1)
    return "\n".join(lines)


def normalize_playlist(text: str) -> str:
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()

    if not text.startswith("#EXTM3U"):
        if not text.startswith("#EXTINF:"):
            raise RuntimeError("Nguồn không phải playlist M3U hợp lệ")
        text = "#EXTM3U\n" + text
    if "#EXTINF:" not in text:
        raise RuntimeError("Playlist nguồn không có kênh")

    return apply_logos(text) + "\n"


def count_channels(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.startswith("#EXTINF:"))


def fetch_source() -> str:
    for attempt in range(1, 5):
        try:
            response = requests.get(
                source_url(),
                timeout=(10, 45),
                allow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "text/plain,text/*,*/*;q=0.8",
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                },
            )
            try:
                response.raise_for_status()
                response.encoding = "utf-8"
                return normalize_playlist(response.text)
            finally:
                response.close()
        except requests.exceptions.SSLError:
            raise
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as error:
            status = error.response.status_code if error.response is not None else None
            if status is not None and status not in (408, 429, 500, 502, 503, 504):
                raise
            if attempt == 4:
                raise
            delay = 5 * attempt
            print(f"Tải nguồn thất bại ({type(error).__name__}); thử lại {attempt}/3 sau {delay}s", flush=True)
            time.sleep(delay)


def encrypt_playlist(text: str, counter: int) -> bytes:
    if counter <= 0:
        raise RuntimeError("Counter VXMENC3 không hợp lệ")

    keypair = load_private_key()
    salt = os.urandom(16)
    iv = os.urandom(12)
    created_at = int(time.time())

    aad = build_aad(counter, VXM_KEY_ID, created_at, salt, iv)
    ciphertext = AESGCM(derive_key(salt)).encrypt(
        iv,
        text.encode("utf-8"),
        aad,
    )

    signed = (
        struct.pack(">QIQ", counter, VXM_KEY_ID, created_at)
        + salt
        + iv
        + struct.pack(">I", len(ciphertext))
        + ciphertext
    )

    signature = keypair.sign(
        VXM_MAGIC + signed,
        ec.ECDSA(hashes.SHA256()),
    )

    return (
        VXM_MAGIC
        + struct.pack(">I", len(signed))
        + signed
        + struct.pack(">I", len(signature))
        + signature
    )


def decrypt_playlist(payload: bytes) -> tuple[str, int]:
    if len(payload) < 96 or payload[:8] != VXM_MAGIC:
        raise RuntimeError("vxm.enc không đúng định dạng VXMENC3")

    pos = 8
    signed_len = struct.unpack(">I", payload[pos:pos + 4])[0]
    pos += 4

    signed = payload[pos:pos + signed_len]
    pos += signed_len

    if len(signed) != signed_len or pos + 4 > len(payload):
        raise RuntimeError("VXMENC3 bị thiếu dữ liệu")

    sig_len = struct.unpack(">I", payload[pos:pos + 4])[0]
    pos += 4
    signature = payload[pos:pos + sig_len]

    if len(signature) != sig_len or pos + sig_len != len(payload):
        raise RuntimeError("VXMENC3 signature length không hợp lệ")

    keypair = load_private_key()

    try:
        keypair.public_key().verify(
            signature,
            VXM_MAGIC + signed,
            ec.ECDSA(hashes.SHA256()),
        )
    except Exception as exc:
        raise RuntimeError("Chữ ký VXMENC3 không hợp lệ") from exc

    if len(signed) < 52:
        raise RuntimeError("VXMENC3 signed body quá ngắn")

    counter, key_id, created_at = struct.unpack(">QIQ", signed[:20])
    salt = signed[20:36]
    iv = signed[36:48]
    cipher_len = struct.unpack(">I", signed[48:52])[0]
    ciphertext = signed[52:52 + cipher_len]

    if counter <= 0 or key_id != VXM_KEY_ID or created_at <= 0:
        raise RuntimeError("Metadata VXMENC3 không hợp lệ")
    if len(ciphertext) != cipher_len or 52 + cipher_len != len(signed):
        raise RuntimeError("Ciphertext VXMENC3 không hợp lệ")

    aad = build_aad(counter, key_id, created_at, salt, iv)

    try:
        plaintext = AESGCM(derive_key(salt)).decrypt(
            iv,
            ciphertext,
            aad,
        )
    except Exception as exc:
        raise RuntimeError("Không giải mã/xác thực được VXMENC3") from exc

    return normalize_playlist(plaintext.decode("utf-8")), counter


def load_current() -> tuple[str, int]:
    path = Path(ENC_FILE)
    if not path.exists():
        raise RuntimeError(f"Không tìm thấy {ENC_FILE}")

    return decrypt_playlist(path.read_bytes())


def validate() -> None:
    text, counter = load_current()
    print(f"VXMENC3 hợp lệ: {count_channels(text)} kênh; counter={counter}")


def sync() -> None:
    source = fetch_source()
    current, counter = load_current()

    print(f"Nguồn mới    : {count_channels(source)} kênh")
    print(f"Danh sách cũ : {count_channels(current)} kênh")

    if source == current:
        print("Không có thay đổi.")
        return

    next_counter = counter + 1
    Path(ENC_FILE).write_bytes(encrypt_playlist(source, next_counter))
    validate()

    print(
        f"FULL REPLACE hoàn tất: {count_channels(source)} kênh; "
        f"counter={next_counter}"
    )


def main() -> None:
    if sys.argv[1:] == ["--validate-only"]:
        validate()
        return

    if sys.argv[1:]:
        raise SystemExit("Cách dùng: update.py [--validate-only]")

    sync()


if __name__ == "__main__":
    main()

# Refresh signed playlist after removing HTVC Ca Nhac (2026-10-16).
