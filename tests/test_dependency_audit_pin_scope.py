from pathlib import Path
import runpy
import pytest

SOURCE = Path(__file__).resolve().parents[1] / 'extensions/python_dependency_environment_governance_tutorial/example.py'

@pytest.mark.parametrize('row,expected', [
    ('pandas[excel]==3.1.1', '未附雜湊'),
    ('package==2.* --hash=sha256:example', '未固定版本'),
    ('package===arbitrary --hash=sha256:example', '未固定版本'),
    ('-r requirements-other.txt', '超出範例範圍'),
    ('package==2.0; python_version >= "3.11" --hash=sha256:example', '超出範例範圍'),
])
def test_finds_unsupported_or_missing_controls(row, expected):
    out = runpy.run_path(str(SOURCE))['audit'](row)
    assert len(out) == 1
    assert expected in out[0][2]

def test_selected_simple_exact_syntax_with_hash_is_recognized():
    assert runpy.run_path(str(SOURCE))['audit'](
        'pandas[excel, test]==3.1.1 --hash=sha256:example') == []
