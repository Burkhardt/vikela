import pytest
from vikela.analysis import analyze


@pytest.mark.parametrize("source", [
	"album = item_id[:8]",
	"stem = item_id + '_' + rendering",
	"parts = raw.split('_'); name = parts[0]; parts = safe; ImageTreeFile(name)",
	"ItemTreePath(root, tree, raw[:cut], convention)",
	"directory = obj.itemId[:10]",
	"item_id.rsplit('_', 1)",
	"re.fullmatch(pattern, item_id)",
	"parts = raw.split('_'); name = parts[0]; ItemTreePath(root, name)",
	"ImageTreeFile(re.sub(pattern, '', raw))",
	"stem = f'{show}_{number:03d}'; ImageFile(stem); RaiFile(root, stem)",
	"RaiFile(root, name=base + '_' + template)",
	"ItemTreePath(root, raw[:cut])",
	"target = f'{item_id}_{template}.mp4'",
])
def test_manual_naming(source):
	finding, = analyze(source)
	assert finding.rule == "RAI024"
	assert finding.severity == "Warning"
	assert "RaiImage" in finding.suggestion


@pytest.mark.parametrize("source", [
	"parts = safe; name = parts[0]; parts = raw.split('_'); ImageTreeFile(name)",
	"token[:8]; raw.split('_'); f'{name}_{other}'",
	"ImageTreeFile(raw); ItemTreePath(root, item_id)",
	"stem = raw.split('_')[0]; stem = parsed.item_id; RaiFile(root, stem)",
	"def a(): stem = raw[:cut]\ndef b(stem): ImageFile(stem)",
])
def test_unrelated_strings_and_structured_names(source):
	assert not analyze(source)


def test_pit_access():
	assert [f.rule for f in analyze('open("x.pit"); Path(f"{key}.pit").read_text(); open("x.pit.bak")')] == ["RAI025","RAI025"]
