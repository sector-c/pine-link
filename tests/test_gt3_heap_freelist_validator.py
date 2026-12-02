import importlib.util
from pathlib import Path

path=Path(__file__).resolve().parents[1]/"research"/"gt3"/"heap_freelist_validator.py"
spec=importlib.util.spec_from_file_location("gt3_heap_freelist_validator",path)
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

def fixture():
    middle=mod.START+0x30
    obj=(mod.START,mod.END,mod.START,middle,0,mod.VPTR)
    words={mod.OBJECT+i*4:v for i,v in enumerate(obj)}
    words.update({mod.START+i*4:v for i,v in enumerate((0,middle,mod.ALLOCATED,mod.ALLOCATED))})
    words.update({middle+i*4:v for i,v in enumerate((mod.START,mod.END,0,0))})
    return words

def test_valid():
    words=fixture()
    result=mod.inspect(lambda a:words.get(a,0))
    assert (result['allocated'],result['free'],result['free_list_nodes'])==(1,1,1)
    assert result['errors']==[]

def test_missing_free_block():
    words=fixture();words[mod.OBJECT+12]=0
    assert 'free-list membership mismatch' in mod.inspect(lambda a:words.get(a,0))['errors']

def test_free_cycle():
    words=fixture();words[mod.START+0x30+12]=mod.START+0x30
    assert 'free-list cycle' in mod.inspect(lambda a:words.get(a,0))['errors']

def test_mixed_flags():
    words=fixture();words[mod.START+12]=0
    assert 'mixed allocation markers' in mod.inspect(lambda a:words.get(a,0))['errors']

def test_uninitialized():
    assert not mod.inspect(lambda a:0)['initialized']
