# 训练依赖：镜像源与安装（Windows / RTX 50 系）

> 目标机器：Windows + NVIDIA RTX 5060 Laptop（sm_120，8GB）+ Python 3.13。
> **关键约束：RTX 50 系必须用 CUDA 12.8+ 的 torch（`cu128`），cu126 及以下会报
> “no kernel image is available”。**

## 版本（2026-11 实测可用的组合）

| 包 | 版本 | 来源 |
|---|---|---|
| Python | **3.13**（3.14 的轮子还不齐） | python.org |
| torch | **2.10.0+cu128**（2.11 也可） | PyTorch 官方 / 阿里云 / 交大 |
| torch-geometric | **2.8.1**（纯 Python，无编译扩展） | PyPI 清华 |
| numpy | ≥1.24 | PyPI 清华 |
| NVIDIA 驱动 | ≥570（本机 592.01，CUDA 13.1，向下兼容 cu128） | — |

> HGT 不需要 `torch-scatter`/`torch-sparse`/`pyg-lib`，只装 `torch-geometric` 本体即可。

## 一键安装（在有网的训练机上）

```powershell
# 仓库根目录
powershell -ExecutionPolicy Bypass -File kg/deps/install_gpu_deps.ps1
```

脚本按顺序回退：**官方 `download.pytorch.org` → 阿里云 → 交大 → 中科大**；
torch 用官方索引/镜像的 `cu128`，PyG 走清华 PyPI；最后跑 `check_gpu.py` 自检。

指定版本：

```powershell
powershell -ExecutionPolicy Bypass -File kg/deps/install_gpu_deps.ps1 -Torch 2.11.0 -PyG 2.8.1
```

## 手动命令（脚本失败时照这个排查）

```powershell
# 1) torch（三选一，按网络情况）
py -3.13 -m pip install torch==2.10.0+cu128 `
  --index-url https://download.pytorch.org/whl/cu128 `
  --extra-index-url https://pypi.tuna.tsinghua.edu.cn/simple

# 阿里云镜像（torch 官方源慢时）
py -3.13 -m pip install torch==2.10.0+cu128 `
  --index-url https://pypi.tuna.tsinghua.edu.cn/simple `
  --find-links https://mirrors.aliyun.com/pytorch-wheels/cu128/

# 2) PyG（纯 Python）
py -3.13 -m pip install torch-geometric==2.8.1 -i https://pypi.tuna.tsinghua.edu.cn/simple

# 3) 自检
py -3.13 kg/deps/check_gpu.py
```

## 镜像源清单

| 用途 | 地址 |
|---|---|
| PyPI（清华） | `https://pypi.tuna.tsinghua.edu.cn/simple` |
| PyPI（阿里云） | `https://mirrors.aliyun.com/pypi/simple` |
| PyPI（中科大） | `https://mirrors.ustc.edu.cn/pypi/simple` |
| torch cu128（官方） | `https://download.pytorch.org/whl/cu128` |
| torch cu128（阿里云） | `https://mirrors.aliyun.com/pytorch-wheels/cu128/` |
| torch cu128（交大） | `https://mirror.sjtu.edu.cn/pytorch-wheels/cu128/` |
| torch cu128（中科大） | `https://mirrors.ustc.edu.cn/pytorch-wheels/cu128/` |

## 离线安装（目标机不能上网）

在任意一台能上网、**同平台（win_amd64）同 Python 小版本**的机器上：

```powershell
powershell -ExecutionPolicy Bypass -File kg/deps/download_wheels.ps1
# 产物：kg/deps/wheels/*.whl（约 3GB，torch 本体 2.7GB）
```

把 `wheels/` 拷到离线机器，然后：

```powershell
py -3.13 -m pip install --no-index --find-links kg/deps/wheels torch torch-geometric numpy
py -3.13 kg/deps/check_gpu.py
```

## 常见错误

| 现象 | 原因 | 处理 |
|---|---|---|
| `torch.cuda.is_available() == False` | 装了 CPU 版 torch | 卸掉重装：`pip uninstall torch`，按上面 cu128 命令装 |
| `no kernel image is available for execution on the device` | torch 是 cu126/cu121，RTX 50 是 sm_120 | 换 `cu128`（torch≥2.7） |
| `Could not find a version that satisfies torch==2.10.0+cu128` | PyPI 没有 `+cu128` 本地版本号 | 必须带 `--index-url download.pytorch.org/whl/cu128` 或 `--find-links` 镜像 |
| `ERROR: No matching distribution found for torch-geometric` | 用了 torch 官方索引（不含 PyG） | PyG 单独用清华 PyPI 装 |
| 训练时 `CUDA out of memory` | 8GB 显存 + batch 太大 | `--batch 1024`，或 `--hidden 128` 先跑通 |
| HGT 报 `metadata` / `rev_*` 相关错 | PyG 版本与 torch 不匹配 | 固定 `torch 2.10.0 + torch-geometric 2.8.1`，把 traceback 贴回来 |
