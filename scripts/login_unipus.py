"""可选：从 Edge 本地配置解密 Unipus SSO 密码并填入登录页。

仅限本机、仅在自己已保存过密码的 Edge profile 上使用。
明文密码只存在于本进程内存，不打印、不落盘、不进入日志。
需要：pip install cryptography
"""
from __future__ import annotations

import base64
import ctypes
import json
import shutil
import sqlite3
import sys
import time
from ctypes import wintypes
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from unipus_ai.config import load_config  # noqa: E402


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def dpapi_unprotect(data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data))
    din = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dout = DATA_BLOB()
    ok = crypt32.CryptUnprotectData(ctypes.byref(din), None, None, None, None, 0, ctypes.byref(dout))
    if not ok:
        raise OSError("CryptUnprotectData failed", ctypes.GetLastError())
    try:
        return ctypes.string_at(dout.pbData, dout.cbData)
    finally:
        kernel32.LocalFree(dout.pbData)


def get_password(profile: Path) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    db_copy = PROJECT_ROOT / "tmp_LoginData.db"
    shutil.copy2(profile / "Default" / "Login Data", db_copy)
    con = sqlite3.connect(db_copy)
    try:
        row = con.execute(
            "select password_value from logins where signon_realm like '%sso.unipus.cn%' "
            "order by date_last_used desc limit 1"
        ).fetchone()
    finally:
        con.close()
        db_copy.unlink(missing_ok=True)
    if not row:
        raise SystemExit("Edge 配置中没有 sso.unipus.cn 的已保存密码")
    blob = row[0]
    state = json.loads((profile / "Local State").read_text(encoding="utf-8"))
    key = dpapi_unprotect(base64.b64decode(state["os_crypt"]["encrypted_key"])[5:])
    if blob[:3] != b"v10":
        raise RuntimeError(f"不支持的密码块前缀：{blob[:3]!r}")
    nonce, body = blob[3:15], blob[15:]
    return AESGCM(key).decrypt(nonce, body, None).decode("utf-8")


def main() -> int:
    cfg = load_config()
    profile = cfg.path("browser.profile_dir", "D:/edge-cdp/User Data")
    try:
        from selenium import webdriver
        from selenium.webdriver.common.keys import Keys
    except ImportError:
        raise SystemExit("需要 selenium：pip install selenium")

    pwd = get_password(profile)
    print("password-len", len(pwd))

    opts = webdriver.EdgeOptions()
    opts.add_experimental_option("debuggerAddress", f"127.0.0.1:{cfg.get('browser.cdp_port', 9333)}")
    drv = webdriver.Edge(options=opts)
    for handle in drv.window_handles:
        drv.switch_to.window(handle)
        if "sso.unipus.cn" in (drv.current_url or ""):
            break
    print("tab", drv.current_url)

    fields = drv.find_elements("css selector", "input[name=password]")
    if not fields:
        print("already logged in? url:", drv.current_url)
        return 0
    field = fields[0]
    field.click()
    field.send_keys(Keys.CONTROL, "a")
    field.send_keys(Keys.BACKSPACE)
    field.send_keys(pwd)
    time.sleep(0.4)

    for box in drv.find_elements("css selector", "input[type=checkbox]"):
        if (box.get_attribute("name") or "") != "rememberMe" and not box.is_selected():
            box.click()

    for selector in ("button.btn-login", ".btn-login", "button[type=submit]", ".login-btn"):
        els = drv.find_elements("css selector", selector)
        if els:
            els[0].click()
            break
    else:
        field.send_keys(Keys.ENTER)

    for _ in range(30):
        time.sleep(1)
        if "sso.unipus.cn" not in (drv.current_url or ""):
            break
    print("after url", drv.current_url)
    print("title", drv.title)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
