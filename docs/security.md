# 安全与隐私

## 凭据

- 账号/密码**不写入** `config.yaml`、`.env`、代码或文档。
- 登录在浏览器里手动完成；登录态保存在专用 Edge profile（`D:\AI\edge-cdp\User Data`）。
- `scripts/login_unipus.py` 仅在需要自动化填表时使用：从本机 Edge 配置读取已保存密码，明文只存在进程内存，不打印、不落盘。
- `.env` 只放 LLM API Key，且已被 `.gitignore` 忽略。

## 数据

- `data/`、`output/` 可能包含课程内容、作文、截图，已被 `.gitignore` 排除。
- 不把 `progress.json`、`leafmeta.json` 上传到公共仓库。
- 截图可能包含姓名/学号，分享前先打码。

## 操作边界

- 只操作当前登录账号在本机浏览器中的页面。
- 不调用平台服务端写接口，不修改服务端数据；所有提交等价于人工点击。
- 不绕过付费、权限、验证码或风控机制。
- 平台服务条款由使用者自行确认。

## 上传前检查

```bash
python - <<'PY'
# 简单敏感串扫描（示例）
import pathlib, re
patterns = [r"password\s*=", r"sk-[A-Za-z0-9]{20,}", r"cookie", r"token"]
for p in pathlib.Path(".").rglob("*"):
    if p.is_file() and p.suffix in (".py", ".md", ".yaml", ".yml", ".json", ".tsv"):
        text = p.read_text(encoding="utf-8", errors="ignore")
        for pat in patterns:
            if re.search(pat, text, re.I):
                print(p, "->", pat)
PY
```
