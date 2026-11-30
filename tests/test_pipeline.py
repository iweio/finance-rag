from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "脚本"))

import pipeline as P  # noqa: E402


def test_markdown_pipeline_does_not_import_pdf_or_docx():
    code = ("import sys; sys.path.insert(0, '脚本'); "
            "import pipeline, md_slice_flow; "
            "print('docx' in sys.modules, 'fitz' in sys.modules)")
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                            capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False False"


def test_markdown_and_metadata_are_one_to_one():
    assert P.md_doc_ids() == set(P.load_meta())


def test_md_path_is_unique_markdown_file():
    path = P.md_path("NPC-001")
    assert path.endswith(".md")
    assert Path(path).is_file()


def test_md_path_refuses_ambiguous_names(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "MD_DIR", str(tmp_path))
    (tmp_path / "X-001-甲.md").write_text("# 甲", encoding="utf-8")
    (tmp_path / "X-001-乙.md").write_text("# 乙", encoding="utf-8")
    with pytest.raises(SystemExit, match="不是唯一命中"):
        P.md_path("X-001")


def test_single_doc_run_writes_isolated_chunks(tmp_path):
    row = P.load_meta()["NPC-001"]
    res = P.run([row], out_dir=str(tmp_path), expect_chunks=None)
    target = tmp_path / "NPC-001.jsonl"
    assert target.is_file()
    chunks = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()
              if line.strip()]
    assert len(chunks) == res["total"] > 0
    assert len({c["clause_id"] for c in chunks}) == len(chunks)
    assert all(c["text"].strip() and c["embed_text"].strip() for c in chunks)
    assert all(c["doc_id"] == "NPC-001" for c in chunks)


def test_dry_run_does_not_write(tmp_path):
    row = P.load_meta()["NPC-001"]
    res = P.run([row], dry=True, out_dir=str(tmp_path))
    assert res["total"] > 0
    assert list(tmp_path.iterdir()) == []


def test_full_corpus_slices_to_baseline(tmp_path):
    meta = P.load_meta()
    res = P.run(list(meta.values()), out_dir=str(tmp_path), expect_chunks=8669)
    assert res["total"] == 8669
    assert len(list(tmp_path.glob("*.jsonl"))) == len(meta)


def test_md_test_ingest_rejects_production_collection(monkeypatch):
    import md_test_pipeline as M

    monkeypatch.setenv("MILVUS_COLLECTION", "finance_clause")
    monkeypatch.setattr(M, "TEST_COLLECTION", "finance_clause")
    with pytest.raises(SystemExit, match="拒绝写入生产集合"):
        M.cmd_ingest(None)