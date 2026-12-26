param(
    [int]$Port = 9333,
    [string]$Profile = "D:\AI\edge-cdp\User Data"
)

$candidates = @(
    "$env:ProgramFiles(x86)\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
)
$edge = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) {
    Write-Error "找不到 msedge.exe，请确认已安装 Microsoft Edge"
    exit 1
}

New-Item -ItemType Directory -Force -Path $Profile | Out-Null

$edgeArgs = @(
    "--remote-debugging-port=$Port",
    "--user-data-dir=$Profile",
    "--no-first-run",
    "--no-default-browser-check",
    "https://uai.unipus.cn/"
)
Start-Process -FilePath $edge -ArgumentList $edgeArgs
Write-Output "Edge 已启动：CDP 端口 $Port，profile $Profile"
Write-Output "请在窗口内登录 U校园 / iWrite，然后运行：python run.py doctor"
