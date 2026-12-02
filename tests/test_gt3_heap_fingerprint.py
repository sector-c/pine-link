import importlib.util
from pathlib import Path
P = Path(__file__).resolve().parents[1]/"research"/"gt3"/"heap_fingerprint.py"
spec=importlib.util.spec_from_file_location("heap_fingerprint",P)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def test_identical_chains_match():
    a=[[0x1000,0x1040,-1,-1],[0x1040,0x2000,0,0]]
    assert m.compare(a,list(map(list,a)))["same"]

def test_changed_header_not_just_count():
    a=[[0x1000,0x1040,-1,-1]]
    b=[[0x1000,0x1050,-1,-1]]
    r=m.compare(a,b)
    assert not r["same"] and r["changed_headers"]==["0x00001000"]

def test_added_or_removed_header():
    a=[[0x1000,0x2000,0,0]]
    b=[[0x1000,0x1050,-1,-1],[0x1050,0x2000,0,0]]
    r=m.compare(a,b)
    assert not r["same"] and r["added_headers"]==["0x00001050"]

def test_missing_snapshot_rejected():
    assert "error" in m.compare([],[])
