"""Design checks for a transit gateway that uses policy tables. Each finding has a code, a severity and a message."""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from .model import ANY, PORT_PROTOCOLS, Packet, PolicyRule, PolicyTable, TransitGateway, _network, _ports

MAX_RULE_NUMBER = 50_000
ENTRIES_PER_GATEWAY = 200        # adjustable quota at launch
TABLES_PER_GATEWAY = 20


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str        # error, warning, info
    where: str
    message: str


def _covers(outer: PolicyRule, inner: PolicyRule) -> bool:
    """True when every packet matched by `inner` is also matched by `outer`."""
    for attribute in ("source_cidr", "destination_cidr"):
        a, b = _network(getattr(outer, attribute)), _network(getattr(inner, attribute))
        if a is not None and (b is None or a.version != b.version or not b.subnet_of(a)):
            return False
    if outer.protocol != ANY and outer.protocol != inner.protocol:
        return False
    for a, b in zip(outer.effective_ports(), inner.effective_ports()):
        if a is not None and (b is None or not (a[0] <= b[0] and b[1] <= a[1])):
            return False
    return True


def _is_catch_all(rule: PolicyRule) -> bool:
    return rule.source_cidr == ANY and rule.destination_cidr == ANY and rule.protocol == ANY


def lint_table(table: PolicyTable) -> list[Finding]:
    findings, customer = [], [r for r in table.ordered() if not r.system_managed]
    numbers = [r.number for r in customer]
    for rule in customer:
        where = f"{table.name} rule {rule.number}"
        if not 1 <= rule.number <= MAX_RULE_NUMBER:
            findings.append(Finding("PBR001", "error", where, f"rule number must be between 1 and {MAX_RULE_NUMBER}"))
        if numbers.count(rule.number) > 1:
            findings.append(Finding("PBR002", "error", where, "duplicate rule number"))
        if rule.protocol not in PORT_PROTOCOLS and (rule.source_ports != ANY or rule.destination_ports != ANY):
            findings.append(Finding("PBR003", "error", where,
                                    "port range set without protocol 6 (TCP) or 17 (UDP): the API rejects the request, and the console resets the ports to Any"))
        for name in ("source_ports", "destination_ports"):
            try:
                _ports(getattr(rule, name))
            except ValueError as error:
                findings.append(Finding("PBR004", "error", where, str(error)))
    for index, rule in enumerate(customer):
        for earlier in customer[:index]:
            if _covers(earlier, rule):
                severity = "warning" if earlier.target_route_table != rule.target_route_table else "info"
                findings.append(Finding("PBR010", severity, f"{table.name} rule {rule.number}",
                                        f"never matches: rule {earlier.number} covers the same traffic first"))
                break
    if not table.rules:
        findings.append(Finding("PBR021", "error", table.name, "empty policy table: every packet arriving on an associated attachment is dropped"))
        return findings
    if not any(_is_catch_all(r) for r in customer):
        findings.append(Finding("PBR020", "warning", table.name,
                                "no catch-all rule: traffic that matches no rule is dropped (implicit deny)"))
    if len(customer) > 1 and all(b - a == 1 for a, b in zip(sorted(numbers), sorted(numbers)[1:])):
        findings.append(Finding("PBR030", "info", table.name, "consecutive rule numbers leave no room to insert a rule later"))
    return findings


def lint_gateway(gateway: TransitGateway, probes: list[Packet] | None = None) -> list[Finding]:
    findings = []
    for table in gateway.policy_tables.values():
        findings.extend(lint_table(table))
        for rule in table.rules:
            if rule.target_route_table not in gateway.route_tables:
                findings.append(Finding("PBR040", "error", f"{table.name} rule {rule.number}",
                                        f"target route table {rule.target_route_table} does not exist"))
    entries = sum(len([r for r in t.rules if not r.system_managed]) for t in gateway.policy_tables.values())
    if entries > ENTRIES_PER_GATEWAY:
        findings.append(Finding("PBR050", "error", "gateway", f"{entries} entries exceed the default quota of {ENTRIES_PER_GATEWAY} per transit gateway"))
    if len(gateway.policy_tables) > TABLES_PER_GATEWAY:
        findings.append(Finding("PBR051", "error", "gateway", f"more than {TABLES_PER_GATEWAY} policy tables"))
    for attachment in gateway.attachments.values():
        if attachment.policy_table and attachment.kind in ("vpn", "connect"):
            findings.append(Finding("PBR060", "error", attachment.name,
                                    "a policy table on a Site-to-Site VPN or Connect attachment stops BGP route advertisement to that peer"))
        if attachment.policy_table and attachment.kind == "peering-cloud-wan":
            findings.append(Finding("PBR061", "error", attachment.name, "customer entries are not supported on Cloud WAN peering attachments"))
        if not attachment.policy_table and not attachment.route_table:
            findings.append(Finding("PBR062", "error", attachment.name, "no route table and no policy table: all traffic from this attachment is dropped"))
    for packet in probes or []:
        forward, back = gateway.trace(packet), gateway.trace(packet.reply())
        where = f"{packet.source}:{packet.source_port} > {packet.destination}:{packet.destination_port}/{packet.protocol}"
        if not forward.delivered:
            findings.append(Finding("PBR070", "error", where, f"forward path {forward.outcome} ({forward.path()})"))
        elif not back.delivered:
            findings.append(Finding("PBR071", "error", where, f"reply path {back.outcome} ({back.path()})"))
        elif forward.inspected != back.inspected:
            findings.append(Finding("PBR072", "error", where,
                                    f"asymmetric inspection: forward {'inspected' if forward.inspected else 'direct'}, reply {'inspected' if back.inspected else 'direct'}; a stateful firewall drops this flow"))
    return findings
