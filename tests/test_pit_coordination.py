import pytest

from vikela.analysis import analyze


@pytest.mark.parametrize("source", [
	'gate = self.pit_dir / ".cava-claim"\nstream = gate.open("xb")',
	'os.open("A.pit.lock", os.O_CREAT | os.O_EXCL)',
	'os.replace(stage, self.canonical_file)',
	'Path("tmp").rename(Path(root) / "Master.flag")',
	'with open("Person.pit", "rb") as f:\n    fcntl.flock(f.fileno(), fcntl.LOCK_EX)',
	'FileLock(f"{key}.pit.lock")',
	'safe_write_sibling_tmp(self.master_flag.path, ticket)',
	'def try_acquire_master(self):\n    gate = temp / digest\n    gate.open("xb")',
])
def test_coordination_is_an_error_inside_the_engine(source):
	hit, = [f for f in analyze(source, "umgodi/store.py") if f.rule == "RAI026"]
	assert hit.severity == "Error" and "Master.flag" in hit.suggestion


def test_process_memory_immutable_files_and_non_pit_work_are_allowed():
	source = """
with threading.Lock():
    safe_write_in_place(self.canonical_file, payload)
change.open("xb")
archive.open("xb")
os.replace(stage, "cache.json")
info = "Master.flag"
def unrelated(info):
    info.replace("a", "b")
"""
	assert not [f for f in analyze(source) if f.rule == "RAI026"]


def test_pylint_reports_error_for_gate(tmp_path):
	import json
	import subprocess
	import sys

	source = tmp_path / "claim.py"
	source.write_text('gate = root / ".cava-claim"\ngate.open("xb")\n')
	result = subprocess.run([
		sys.executable, "-m", "pylint", "--load-plugins=vikela", "--disable=all", "--enable=E9026",
		"--persistent=no", "--output-format=json", str(source),
	], text=True, capture_output=True)
	assert result.returncode == 2, result.stderr
	message, = json.loads(result.stdout)
	assert message["message-id"] == "E9026" and message["line"] == 2
