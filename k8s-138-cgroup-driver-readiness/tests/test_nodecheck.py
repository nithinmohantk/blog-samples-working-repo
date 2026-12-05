import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import nodecheck as nc

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
LOSING = 'kubelet_cri_losing_support{version="1.38.0"} 1\n'


def test_versions():
    assert nc.parse_version("v1.31.4") == (1, 31)
    assert nc.parse_version("1.38.0-rc.0") == (1, 38)
    assert nc.parse_version("") is None
    assert nc.parse_runtime("containerd://1.7.27") == ("containerd", (1, 7))
    assert nc.parse_runtime("cri-o://1.37.5") == ("cri-o", (1, 37))
    assert nc.parse_runtime("docker://29.1.0") == ("docker", (29, 1))
    assert nc.parse_runtime("") == ("", None)


def test_metric_label():
    assert nc.losing_support_label(LOSING) == "1.38.0"
    assert nc.losing_support_label("# HELP kubelet_cri_losing_support x\n# TYPE kubelet_cri_losing_support gauge\n") is None
    assert nc.losing_support_label('kubelet_cri_losing_support{version="1.38.0"} 0\n') is None
    assert nc.losing_support_label('kubelet_cri_losing_support_total{version="1.38.0"} 1\n') is None
    assert nc.losing_support_label("") is None
    assert nc.losing_support_label(None) is None


def test_metric_present_is_fallback_whatever_the_versions_say():
    r = nc.judge("v1.37.0", "containerd://2.4.3", LOSING, "cgroupfs")
    assert r.verdict == nc.FALLBACK and r.metric == "1.38.0" and "cgroupfs" in r.reason


def test_metric_absent_on_a_kubelet_that_asks_is_ok():
    assert nc.judge("v1.34.0", "containerd://1.7.36", "", "systemd").verdict == nc.OK
    assert nc.judge("v1.38.0-rc.0", "docker://29.1.0", "", None).verdict == nc.OK


def test_kubelets_before_the_metric_existed_are_judged_by_runtime_version():
    # Seen in the lab: kubelet v1.32.0 on containerd 1.7.24 logs the fallback and exposes no metric.
    r = nc.judge("v1.32.0", "containerd://1.7.24", "", "systemd")
    assert r.verdict == nc.LIKELY_FALLBACK and "added in v1.34" in r.reason
    assert nc.judge("v1.33.7", "containerd://2.1.0", "", "systemd").verdict == nc.LIKELY_OK


def test_old_kubelet_falls_back_to_the_runtime_version():
    assert nc.judge("v1.30.9", "containerd://1.7.20", "", None).verdict == nc.LIKELY_FALLBACK
    assert nc.judge("v1.30.9", "containerd://2.0.1", "", None).verdict == nc.LIKELY_OK
    assert nc.judge("v1.29.2", "cri-o://1.27.4", "", None).verdict == nc.LIKELY_FALLBACK
    assert nc.judge("v1.29.2", "cri-o://1.28.0", "", None).verdict == nc.LIKELY_OK


def test_unreadable_metrics():
    assert nc.judge("v1.37.0", "containerd://1.7.36", None, None).verdict == nc.LIKELY_FALLBACK
    assert nc.judge("v1.37.0", "containerd://2.3.4", None, None).verdict == nc.LIKELY_OK
    r = nc.judge("v1.37.0", "docker://29.1.0", None, None)
    assert r.verdict == nc.UNKNOWN and r.metric == "not read" and r.cgroup_driver == "not read"


def test_fixture_folder_and_exit_code(capsys):
    results = nc.check(nc.SavedFiles(FIXTURES / "mixed"))
    assert [(r.node, r.verdict) for r in results] == [
        ("pool-a-1", nc.OK), ("pool-b-1", nc.FALLBACK), ("pool-c-1", nc.LIKELY_FALLBACK),
        ("pool-d-1", nc.OK), ("pool-e-1", nc.UNKNOWN)]
    assert results[1].cgroup_driver == "cgroupfs"
    assert nc.main(["--from-dir", str(FIXTURES / "mixed")]) == 1
    out = capsys.readouterr().out
    assert "pool-b-1" in out and "5 nodes: 1 FALLBACK, 1 LIKELY-FALLBACK, 2 OK, 1 UNKNOWN" in out


def test_json_output_and_missing_folder(capsys, tmp_path):
    assert nc.main(["--from-dir", str(FIXTURES / "mixed"), "--format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data[1]["verdict"] == "FALLBACK" and data[1]["metric"] == "1.38.0"
    assert nc.main(["--from-dir", str(tmp_path)]) == 2


def test_save_dir_keeps_only_what_the_check_needs(tmp_path):
    class Source(nc.SavedFiles):
        def nodes(self):
            data = super().nodes()
            data["items"][0]["status"]["addresses"] = [{"type": "InternalIP", "address": "10.0.0.5"}]
            return data

        def metrics(self, node):
            text = super().metrics(node)
            return None if text is None else "kubelet_node_name{node=\"secret\"} 1\n" + text

    nc.check(Source(FIXTURES / "mixed"), save_dir=str(tmp_path))
    saved = (tmp_path / "nodes.json").read_text()
    assert "10.0.0.5" not in saved and "pool-a-1" in saved
    assert "secret" not in (tmp_path / "metrics-pool-b-1.txt").read_text()
    again = nc.check(nc.SavedFiles(tmp_path))
    assert [r.verdict for r in again] == [nc.OK, nc.FALLBACK, nc.LIKELY_FALLBACK, nc.OK, nc.UNKNOWN]
