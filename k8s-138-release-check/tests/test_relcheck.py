import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import relcheck  # noqa: E402

HERE = Path(__file__).resolve().parent.parent


def checks(text, path="x.yaml"):
    return [(f.check, f.line) for f in relcheck.scan_text(path, text)]


def test_removed_gate_in_flag_and_in_map():
    assert checks("- --feature-gates=NodeSwap=true,Other=true") == [("R138-GATE", 1)]
    assert checks("featureGates:\n  KubeletTracing: true\n") == [("R138-GATE", 2)]


def test_every_gate_on_one_line_is_reported():
    found = checks("--feature-gates=PodSchedulingReadiness=true,CRDValidationRatcheting=false")
    assert found == [("R138-GATE", 1), ("R138-GATE", 1)]


def test_locked_gate_only_when_false():
    assert checks("PodLevelResources: false") == [("R138-LOCKED", 1)]
    assert checks("PodLevelResources: true") == []


def test_unknown_gate_is_ignored():
    assert checks("--feature-gates=SomeFutureGate=true") == []


def test_removed_api_versions():
    assert checks("path: /apis/metrics.k8s.io/v1alpha1/nodes") == [("R138-API", 1)]
    assert checks("path: /apis/metrics.k8s.io/v1/nodes") == []


def test_ip_leading_zero_needs_an_ip_field():
    assert checks("hostAliases:\n  - ip: 010.1.2.3\n") == [("R138-IP", 2)]
    assert checks("image: registry.example.com/app:010.1.2.3\n") == []
    assert checks("ip: 10.1.2.3") == []


def test_ipv4_mapped_address():
    assert checks('nameservers:\n  - "::ffff:10.0.0.53"\n') == [("R138-IP", 2)]


def test_cidr_with_leading_zero():
    assert checks("loadBalancerSourceRanges:\n  - 010.0.0.0/8\n") == [("R138-IP", 2)]


def test_envfile_rule_only_in_env_files():
    line = "KEY='value'#suffix\n"
    assert checks(line, "app.env") == [("R138-ENVFILE", 1)]
    assert checks(line, "notes.yaml") == []
    assert checks("KEY='value' #comment\n", "app.env") == []


def test_comment_lines_are_skipped_in_yaml():
    assert checks("# --feature-gates=NodeSwap=true") == []


def test_fixtures_before_and_after(capsys):
    assert relcheck.main([str(HERE / "fixtures/before")]) == 1
    before = capsys.readouterr().out
    assert "5 files scanned: 12 action, 0 warn, 0 info" in before
    assert relcheck.main([str(HERE / "fixtures/after")]) == 0
    assert "5 files scanned: 0 action, 0 warn, 0 info" in capsys.readouterr().out


def test_json_output_and_missing_path(capsys):
    assert relcheck.main([str(HERE / "fixtures/before"), "--format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert {d["check"] for d in data} == {"R138-GATE", "R138-LOCKED", "R138-API", "R138-IP", "R138-ENVFILE"}
    assert relcheck.main([str(HERE / "nope")]) == 2
