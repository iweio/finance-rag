"""GPU / PyG 自检：确认 torch 能在这张卡上真正跑 kernel，且 HGTConv 可用。

用法：
    python kg/deps/check_gpu.py

失败时按提示改：RTX 50 系（sm_120）必须装 CUDA 12.8+ 的 torch，CPU 版会显示 cuda_available=False，
cu126 及以下会报 "no kernel image is available for execution on the device"。
"""
from __future__ import annotations

import sys


def fail(msg: str) -> None:
    print(f"\n[FAIL] {msg}")
    sys.exit(1)


def main() -> int:
    print("python :", sys.version.split()[0])
    try:
        import torch
    except ImportError:
        fail("没装 torch。先跑 kg/deps/install_gpu_deps.ps1")
    print("torch  :", torch.__version__)
    print("cuda   :", torch.version.cuda)
    if torch.version.cuda is None:
        fail("装的是 CPU 版 torch。要 RTX 50 必须用 cu128 轮子（见 kg/deps/README.md）")

    if not torch.cuda.is_available():
        fail("torch.cuda.is_available()=False：驱动/toolkit 不匹配，或装成了 CPU 版")
    idx = torch.cuda.current_device()
    name = torch.cuda.get_device_name(idx)
    cap = torch.cuda.get_device_capability(idx)
    mem = torch.cuda.get_device_properties(idx).total_memory / 1024**3
    print("gpu    :", name, f"| capability {cap[0]}.{cap[1]} | {mem:.1f} GB")

    # 真跑一次 matrix multiply，确认 sm_120 kernel 存在（光看 is_available 不够）
    try:
        a = torch.randn(512, 512, device="cuda")
        _ = (a @ a).mean().item()
        torch.cuda.synchronize()
        print("kernel : matmul OK")
    except Exception as exc:  # noqa: BLE001
        fail(f"GPU kernel 跑不起来：{exc}\nRTX 50 系需要 cu128（torch>=2.7），当前 {torch.__version__}")

    if cap[0] < 12:
        print(f"[WARN] capability {cap} < 12.0：不是 50 系，cu128 也能跑，但没必要")
    else:
        print("blackwell(sm_120) 检查通过")

    # PyG + HGT 最小前向
    try:
        import torch_geometric
        from torch_geometric.data import HeteroData
        from torch_geometric.nn import HGTConv
        from torch_geometric.transforms import ToUndirected
    except ImportError as exc:
        fail(f"PyG 导入失败：{exc}（pip install torch-geometric==2.8.1）")
    print("pyg    :", torch_geometric.__version__)

    data = HeteroData()
    data["Clause"].x = torch.randn(4, 8)
    data["Doc"].x = torch.randn(2, 8)
    data["Clause", "IN_DOC", "Doc"].edge_index = torch.tensor([[0, 1, 2, 3], [0, 0, 1, 1]])
    data["Clause", "NEXT", "Clause"].edge_index = torch.tensor([[0, 1], [1, 2]])
    data = ToUndirected()(data)
    meta = data.metadata()
    conv = HGTConv(8, 8, meta, heads=2)
    try:
        out = conv(data.x_dict, data.edge_index_dict)
        assert out["Clause"].shape == (4, 8)
        print("HGTConv: forward OK，边类型 =", len(meta[1]))
    except Exception as exc:  # noqa: BLE001
        fail(f"HGTConv 前向失败：{exc}")

    print("\n[OK] 依赖与 GPU 都就绪。下一步：")
    print("  python kg/features.py")
    print("  python kg/train_hgt.py --device cuda")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
