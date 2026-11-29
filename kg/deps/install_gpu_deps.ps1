# 训练依赖安装（Windows PowerShell）
#
# 用法（在仓库根目录）：
#   powershell -ExecutionPolicy Bypass -File kg/deps/install_gpu_deps.ps1
#   powershell -ExecutionPolicy Bypass -File kg/deps/install_gpu_deps.ps1 -Torch 2.11.0
#
# 前置：Python 3.13（本项目在本机用 3.13.15 验证过接口）、NVIDIA 驱动 >= 570（RTX 50 系 sm_120 需要 cu128）
# 说明：脚本按「官方源 → 阿里云 → 交大 → 中科大」顺序回退；每个源都失败才报错。

param(
  [string]$Python = "py -3.13",
  [string]$Torch  = "2.10.0",
  [string]$Cuda   = "cu128",
  [string]$PyG    = "2.8.1",
  [switch]$SkipVerify
)

$ErrorActionPreference = "Stop"

function Run($cmd) {
  Write-Host ">> $cmd" -ForegroundColor Cyan
  Invoke-Expression $cmd
  if ($LASTEXITCODE -ne 0) { throw "命令失败（exit $LASTEXITCODE）：$cmd" }
}

function Test-Python($cmd) {
  try {
    Invoke-Expression "$cmd -c `"import sys`"" 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
  } catch { return $false }
}

Write-Host "== 0. 检查 Python ==" -ForegroundColor Green
if (-not (Test-Python $Python)) {
  foreach ($cand in @("py -3.13", "py -3", "python")) {
    if (Test-Python $cand) {
      Write-Warning ("找不到 " + $Python + "，改用 " + $cand)
      $Python = $cand
      break
    }
  }
}
if (-not (Test-Python $Python)) {
  throw "找不到可用的 Python。装 Python 3.13（勾选 Add to PATH），或用 -Python 指定 python.exe 完整路径。"
}
Run "$Python -c `"import sys, platform; print(sys.version); print(platform.machine())`""
try { Run "$Python -m pip install --upgrade pip" } catch { Write-Warning "pip 升级失败（离线/镜像不可达），继续用现有版本" }

Write-Host "== 1. 安装 torch $Torch+$Cuda ==" -ForegroundColor Green
$attempts = @(
  @{ name = "官方 download.pytorch.org"; args = "--index-url https://download.pytorch.org/whl/$Cuda --extra-index-url https://pypi.tuna.tsinghua.edu.cn/simple" },
  @{ name = "阿里云 pytorch-wheels";     args = "--index-url https://pypi.tuna.tsinghua.edu.cn/simple --find-links https://mirrors.aliyun.com/pytorch-wheels/$Cuda/" },
  @{ name = "交大 pytorch-wheels";       args = "--index-url https://pypi.tuna.tsinghua.edu.cn/simple --find-links https://mirror.sjtu.edu.cn/pytorch-wheels/$Cuda/" },
  @{ name = "中科大 pytorch-wheels";     args = "--index-url https://pypi.tuna.tsinghua.edu.cn/simple --find-links https://mirrors.ustc.edu.cn/pytorch-wheels/$Cuda/" }
)

$ok = $false
foreach ($a in $attempts) {
  Write-Host "  尝试：$($a.name)" -ForegroundColor Yellow
  try {
    Run "$Python -m pip install torch==$Torch+$Cuda $($a.args)"
    $ok = $true
    break
  } catch {
    Write-Warning "  $($a.name) 失败，换下一个源"
  }
}
if (-not $ok) {
  throw "所有 torch 源都失败。检查网络/代理，或改用离线包：见 kg/deps/README.md「离线安装」"
}

Write-Host "== 2. 安装 torch-geometric $PyG（纯 Python，走清华 PyPI）==" -ForegroundColor Green
Run "$Python -m pip install torch-geometric==$PyG --index-url https://pypi.tuna.tsinghua.edu.cn/simple"

Write-Host "== 3. 安装 numpy（若缺）==" -ForegroundColor Green
Run "$Python -m pip install `"numpy>=1.24`" --index-url https://pypi.tuna.tsinghua.edu.cn/simple"

if (-not $SkipVerify) {
  Write-Host "== 4. GPU / PyG 自检 ==" -ForegroundColor Green
  Run "$Python `"$PSScriptRoot\check_gpu.py`""
}

Write-Host "`n完成。下一步：python kg/features.py && python kg/train_hgt.py --device cuda" -ForegroundColor Green
