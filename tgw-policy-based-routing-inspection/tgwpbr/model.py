"""Evaluation model for transit gateway policy tables and route tables.

It follows the documented behaviour at launch: system-managed entries first, then customer entries in ascending
rule number, first match wins, implicit deny when nothing matches; the matched entry selects a route table,
which forwards by longest destination prefix. It is a model for design review, not an emulator of the service.
"""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from typing import Optional

TCP, UDP, ICMP, GRE = "6", "17", "1", "47"
PORT_PROTOCOLS = {TCP, UDP}
ANY = "*"


def _network(value: str) -> Optional[ipaddress._BaseNetwork]:
    return None if value in (ANY, "", None) else ipaddress.ip_network(value)


def _ports(value: str) -> Optional[tuple[int, int]]:
    if value in (ANY, "", None):
        return None
    low, _, high = str(value).partition("-")
    low_n, high_n = int(low), int(high or low)
    if not 0 <= low_n <= high_n <= 65535:
        raise ValueError(f"invalid port range {value!r}")
    return low_n, high_n


@dataclass(frozen=True)
class Packet:
    source: str
    destination: str
    protocol: str = TCP
    source_port: int = 0
    destination_port: int = 0

    def reply(self) -> "Packet":
        return Packet(self.destination, self.source, self.protocol, self.destination_port, self.source_port)


@dataclass(frozen=True)
class PolicyRule:
    number: int
    target_route_table: str
    source_cidr: str = ANY
    destination_cidr: str = ANY
    protocol: str = ANY
    source_ports: str = ANY
    destination_ports: str = ANY
    system_managed: bool = False

    def effective_ports(self) -> tuple[Optional[tuple[int, int]], Optional[tuple[int, int]]]:
        """Port ranges apply to TCP and UDP only; for every other protocol the service sets them to Any."""
        if self.protocol not in PORT_PROTOCOLS:
            return None, None
        return _ports(self.source_ports), _ports(self.destination_ports)

    def matches(self, packet: Packet) -> bool:
        source, destination = _network(self.source_cidr), _network(self.destination_cidr)
        if source is not None and ipaddress.ip_address(packet.source) not in source:
            return False
        if destination is not None and ipaddress.ip_address(packet.destination) not in destination:
            return False
        if self.protocol != ANY and packet.protocol != self.protocol:
            return False
        source_ports, destination_ports = self.effective_ports()
        if source_ports and not source_ports[0] <= packet.source_port <= source_ports[1]:
            return False
        if destination_ports and not destination_ports[0] <= packet.destination_port <= destination_ports[1]:
            return False
        return True

    def request(self) -> dict:
        """The PolicyRule structure of CreateTransitGatewayPolicyTableEntry. Omitted fields mean Any."""
        rule = {}
        if self.source_cidr != ANY: rule["SourceCidrBlock"] = self.source_cidr
        if self.destination_cidr != ANY: rule["DestinationCidrBlock"] = self.destination_cidr
        if self.protocol != ANY: rule["Protocol"] = self.protocol
        if self.protocol in PORT_PROTOCOLS:
            if self.source_ports != ANY: rule["SourcePortRange"] = self.source_ports
            if self.destination_ports != ANY: rule["DestinationPortRange"] = self.destination_ports
        return rule


@dataclass
class PolicyTable:
    name: str
    rules: list[PolicyRule] = field(default_factory=list)

    def ordered(self) -> list[PolicyRule]:
        return sorted(self.rules, key=lambda r: (not r.system_managed, r.number))

    def select(self, packet: Packet) -> Optional[PolicyRule]:
        return next((rule for rule in self.ordered() if rule.matches(packet)), None)


BLACKHOLE = "blackhole"


@dataclass
class RouteTable:
    name: str
    routes: dict[str, str] = field(default_factory=dict)      # destination prefix -> attachment name or BLACKHOLE

    def lookup(self, destination: str) -> Optional[str]:
        address = ipaddress.ip_address(destination)
        best = None
        for prefix, target in self.routes.items():
            network = ipaddress.ip_network(prefix)
            if address in network and (best is None or network.prefixlen > best[0].prefixlen):
                best = (network, target)
        return best[1] if best else None


@dataclass
class Attachment:
    name: str
    kind: str = "vpc"                       # vpc, vpn, connect, direct-connect-gateway, peering
    cidrs: tuple[str, ...] = ()
    route_table: Optional[str] = None       # an attachment has a route table or a policy table, never both
    policy_table: Optional[str] = None
    inspection: bool = False                # traffic delivered here is inspected and sent back to the gateway

    def owns(self, address: str) -> bool:
        return any(ipaddress.ip_address(address) in ipaddress.ip_network(c) for c in self.cidrs)


@dataclass
class Hop:
    ingress: str
    rule: Optional[int]
    route_table: Optional[str]
    egress: Optional[str]


@dataclass
class Trace:
    packet: Packet
    hops: list[Hop]
    outcome: str                            # delivered, dropped-no-policy, dropped-no-route, dropped-blackhole, loop

    @property
    def inspected(self) -> bool:
        return any(h.egress and h.egress.startswith("inspection") for h in self.hops)

    @property
    def delivered(self) -> bool:
        return self.outcome == "delivered"

    def path(self) -> str:
        names = [self.hops[0].ingress] + [h.egress or self.outcome for h in self.hops] if self.hops else []
        return " > ".join(names)


@dataclass
class TransitGateway:
    attachments: dict[str, Attachment]
    route_tables: dict[str, RouteTable]
    policy_tables: dict[str, PolicyTable] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for attachment in self.attachments.values():
            if attachment.route_table and attachment.policy_table:
                raise ValueError(f"{attachment.name}: an attachment has a route table or a policy table, not both")

    def ingress_for(self, address: str) -> Attachment:
        for attachment in self.attachments.values():
            if not attachment.inspection and attachment.owns(address):
                return attachment
        raise LookupError(f"no attachment owns {address}")

    def forward(self, packet: Packet, ingress: Attachment) -> Hop:
        rule_number, table_name = None, ingress.route_table
        if ingress.policy_table:
            rule = self.policy_tables[ingress.policy_table].select(packet)
            if rule is None:
                return Hop(ingress.name, None, None, None)              # implicit deny
            rule_number, table_name = rule.number, rule.target_route_table
        if table_name is None:
            return Hop(ingress.name, None, None, None)
        return Hop(ingress.name, rule_number, table_name, self.route_tables[table_name].lookup(packet.destination))

    def trace(self, packet: Packet, max_hops: int = 6) -> Trace:
        ingress, hops = self.ingress_for(packet.source), []
        for _ in range(max_hops):
            hop = self.forward(packet, ingress)
            hops.append(hop)
            if hop.route_table is None:
                return Trace(packet, hops, "dropped-no-policy")
            if hop.egress is None:
                return Trace(packet, hops, "dropped-no-route")
            if hop.egress == BLACKHOLE:
                return Trace(packet, hops, "dropped-blackhole")
            egress = self.attachments[hop.egress]
            if not egress.inspection:
                return Trace(packet, hops, "delivered" if egress.owns(packet.destination) else "dropped-no-route")
            ingress = egress                                            # the firewall sends the packet back
        return Trace(packet, hops, "loop")
