# 离线 wheel 下载（在任意一台「能上网」的 Windows 机器上跑，平台需一致：win_amd64 + 同 Python 小版本）
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File kg/deps/download_wheels.ps1
#   powershell -ExecutionPolicy Bypass -File kg/deps/download_wheels.ps1 -Torch 2.11.0 -Python "py -3.13"
#
# 产物：kg/deps/wheels/*.whl（约 3GB，torch cu128 本体占 2.7GB）
# 拷到离线机器后：
#   pip install --no-index --find-links kg/deps/wheels torch torch-geometric numpy

param(
  [string]$Python = "py -3.13",
  [string]$Torch  = "2.10.0",
  [string]$Cuda   = "cu128",
  [string]$PyG    = "2.8.1",
  [string]$Out    = "wheels"
)

$ErrorActionPreference = "Stop"
$dir = Join-Path $PSScriptRoot $Out
New-Item -ItemType Directory -Force -Path $dir | Out-Null

Write-Host "下载到 $dir（约 3GB，耐心等）" -ForegroundColor Cyan

$args1 = "--index-url https://download.pytorch.org/whl/$Cuda " +
         "--extra-index-url https://pypi.tuna.tsinghua.edu.cn/simple " +
         "--only-binary=:all: -d `"$dir`""
Invoke-Expression "$Python -m pip download torch==$Torch+$Cuda $args1"
if ($LASTEXITCODE -ne 0) { throw "torch 下载失败；可把 index-url 换成阿里云 find-links（见 install_gpu_deps.ps1）" }

$args2 = "--index-url https://pypi.tuna.tsinghua.edu.cn/simple --only-binary=:all: -d `"$dir`""
Invoke-Expression "$Python -m pip download torch-geometric==$PyG numpy $args2"
if ($LASTEXITCODE -ne 0) { throw "PyG/numpy 下载失败" }

Get-ChildItem $dir -Filter *.whl | Select-Object Name, @{n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } } |
  Sort-Object MB -Descending | Select-Object -First 12 | Format-Table -AutoSize
Write-Host "`n完成：$((Get-ChildItem $dir -Filter *.whl).Count) 个 wheel" -ForegroundColor Green
