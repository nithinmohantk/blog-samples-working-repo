import pytest

from tgwpbr.designs import FLOWS, compare, inspect_everything, policy_based, policy_based_forward_only, split_vpcs
from tgwpbr.lint import lint_gateway, lint_table
from tgwpbr.model import ANY, GRE, ICMP, TCP, UDP, Attachment, Packet, PolicyRule, PolicyTable, RouteTable, TransitGateway


def table(*rules):
    return PolicyTable("pt", list(rules))


def test_lowest_rule_number_wins():
    t = table(PolicyRule(200, "b"), PolicyRule(100, "a", source_cidr="10.1.10.0/24"))
    assert t.select(Packet("10.1.10.5", "10.2.0.1")).target_route_table == "a"
    assert t.select(Packet("10.1.11.5", "10.2.0.1")).target_route_table == "b"


def test_system_managed_entries_are_evaluated_first():
    t = table(PolicyRule(1, "customer"), PolicyRule(40000, "system", system_managed=True))
    assert t.select(Packet("10.0.0.1", "10.0.0.2")).target_route_table == "system"


def test_no_match_is_dropped():
    gateway = policy_based()
    gateway.policy_tables["pt-spoke-a"] = table(PolicyRule(100, "rt-inspect", source_cidr="10.1.10.0/24"))
    trace = gateway.trace(Packet("10.1.1.10", "10.2.1.10", TCP, 1, 443))
    assert trace.outcome == "dropped-no-policy"


@pytest.mark.parametrize("protocol", [ICMP, GRE, ANY])
def test_ports_are_ignored_unless_tcp_or_udp(protocol):
    rule = PolicyRule(10, "a", protocol=protocol, destination_ports="443")
    assert rule.effective_ports() == (None, None)
    packet_protocol = ICMP if protocol == ANY else protocol
    assert rule.matches(Packet("10.0.0.1", "10.0.0.2", packet_protocol, 0, 0))
    assert "DestinationPortRange" not in rule.request()


def test_port_range_and_protocol_match():
    rule = PolicyRule(10, "a", protocol=TCP, destination_ports="5432-5433")
    assert rule.matches(Packet("10.0.0.1", "10.0.0.2", TCP, 40000, 5433))
    assert not rule.matches(Packet("10.0.0.1", "10.0.0.2", TCP, 40000, 5434))
    assert not rule.matches(Packet("10.0.0.1", "10.0.0.2", UDP, 40000, 5432))
    assert rule.request() == {"Protocol": "6", "DestinationPortRange": "5432-5433"}


def test_ipv6_cidr_matches():
    rule = PolicyRule(10, "a", source_cidr="2001:db8:1::/48")
    assert rule.matches(Packet("2001:db8:1::10", "2001:db8:2::10"))
    assert not rule.matches(Packet("2001:db8:3::10", "2001:db8:2::10"))


def test_route_table_uses_longest_prefix():
    rt = RouteTable("rt", {"10.0.0.0/8": "a", "10.2.20.0/24": "b", "0.0.0.0/0": "c"})
    assert (rt.lookup("10.2.20.9"), rt.lookup("10.9.9.9"), rt.lookup("192.0.2.1")) == ("b", "a", "c")


def test_attachment_cannot_have_both_tables():
    with pytest.raises(ValueError):
        TransitGateway({"a": Attachment("a", route_table="rt", policy_table="pt")}, {"rt": RouteTable("rt")}, {"pt": table()})


def test_blackhole_route_drops():
    gateway = policy_based()
    gateway.route_tables["rt-direct"].routes["10.2.1.0/24"] = "blackhole"
    assert gateway.trace(Packet("10.1.1.10", "10.2.1.10", TCP, 1, 443)).outcome == "dropped-blackhole"


def test_policy_based_design_meets_the_requirement_exactly():
    row = next(r for r in compare() if r["design"] == "Policy-based routing")
    assert row["attachments"] == 3 and row["policy_entries"] == 6
    assert row["delivered"] == row["symmetric"] == len(FLOWS)
    assert row["inspected_when_required"] == row["required"] == 4
    assert row["inspected_unnecessarily"] == 0


def test_inspect_everything_cannot_bypass():
    row = next(r for r in compare() if r["design"] == "Inspect everything")
    assert row["inspected_when_required"] == 4 and row["inspected_unnecessarily"] == 4


def test_split_vpcs_needs_five_attachments_and_still_ignores_the_port():
    row = next(r for r in compare() if r["design"] == "Split VPCs")
    assert row["attachments"] == 5 and row["symmetric"] == len(FLOWS) and row["inspected_when_required"] == 4
    assert row["inspected_unnecessarily"] == 1
    metrics = next(f for f in row["flows"] if "metrics" in f["flow"])
    assert metrics["forward"] and not metrics["required"]


def test_lint_clean_design_has_no_errors():
    findings = lint_gateway(policy_based(), [p for _, p, _ in FLOWS])
    assert [f for f in findings if f.severity == "error"] == []


def test_lint_finds_asymmetric_inspection_when_reverse_rules_are_missing():
    findings = lint_gateway(policy_based_forward_only(), [p for _, p, _ in FLOWS])
    assert sum(f.code == "PBR072" for f in findings) == 4


def test_lint_shadowed_rule_and_missing_catch_all():
    t = table(PolicyRule(100, "rt-direct", source_cidr="10.1.0.0/16"), PolicyRule(200, "rt-inspect", source_cidr="10.1.10.0/24"))
    codes = {(f.code, f.severity) for f in lint_table(t)}
    assert ("PBR010", "warning") in codes and ("PBR020", "warning") in codes


def test_lint_port_without_protocol():
    assert any(f.code == "PBR003" for f in lint_table(table(PolicyRule(100, "a", destination_ports="443"), PolicyRule(200, "b"))))


def test_lint_rule_number_range_duplicates_and_consecutive():
    codes = [f.code for f in lint_table(table(PolicyRule(0, "a"), PolicyRule(50001, "a"), PolicyRule(7, "a"), PolicyRule(7, "b")))]
    assert codes.count("PBR001") == 2 and codes.count("PBR002") == 2
    assert any(f.code == "PBR030" for f in lint_table(table(PolicyRule(1, "a", source_cidr="10.0.0.0/8"), PolicyRule(2, "b"))))


def test_lint_vpn_attachment_and_quota():
    gateway = policy_based()
    gateway.attachments["vpn"] = Attachment("vpn", kind="vpn", cidrs=("192.168.0.0/16",), policy_table="pt-spoke-a")
    gateway.policy_tables["big"] = PolicyTable("big", [PolicyRule(n, "rt-direct", source_cidr=f"10.{n % 250}.{n // 250}.0/24") for n in range(1, 200)] + [PolicyRule(40000, "rt-direct")])
    codes = [f.code for f in lint_gateway(gateway)]
    assert "PBR060" in codes and "PBR050" in codes


def test_lint_unknown_target_and_unassociated_attachment():
    gateway = policy_based()
    gateway.policy_tables["pt-spoke-a"].rules.append(PolicyRule(300, "rt-missing", source_cidr="10.1.99.0/24"))
    gateway.attachments["orphan"] = Attachment("orphan", cidrs=("10.9.0.0/16",))
    codes = [f.code for f in lint_gateway(gateway)]
    assert "PBR040" in codes and "PBR062" in codes


def test_lint_empty_policy_table():
    assert [f.code for f in lint_table(table())] == ["PBR021"]
