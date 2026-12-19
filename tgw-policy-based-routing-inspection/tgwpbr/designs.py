"""The scenario of the article in three designs, and a traffic matrix to compare them.

Requirement: traffic to or from the sensitive subnet 10.1.10.0/24, and PostgreSQL traffic (TCP 5432) to the
database subnet in spoke B, must pass the inspection VPC in both directions. Everything else between the two
spokes goes direct.
"""
from __future__ import annotations

from .model import TCP, UDP, ICMP, Attachment, Packet, PolicyRule, PolicyTable, RouteTable, TransitGateway

SPOKE_A, SENSITIVE, SPOKE_B, DATABASE = "10.1.0.0/16", "10.1.10.0/24", "10.2.0.0/16", "10.2.20.0/24"
INSPECTION = "10.100.0.0/16"


def _base_tables() -> dict[str, RouteTable]:
    return {
        "rt-direct": RouteTable("rt-direct", {SPOKE_A: "spoke-a", SPOKE_B: "spoke-b"}),
        "rt-inspect": RouteTable("rt-inspect", {"0.0.0.0/0": "inspection"}),
        "rt-post-inspection": RouteTable("rt-post-inspection", {SPOKE_A: "spoke-a", SPOKE_B: "spoke-b"}),
    }


def policy_based() -> TransitGateway:
    """Three attachments. Policy tables on the two spokes select between the direct and the inspection route table."""
    tables = {
        "pt-spoke-a": PolicyTable("pt-spoke-a", [
            PolicyRule(100, "rt-inspect", source_cidr=SENSITIVE),
            PolicyRule(200, "rt-inspect", destination_cidr=DATABASE, protocol=TCP, destination_ports="5432"),
            PolicyRule(1000, "rt-direct"),
        ]),
        "pt-spoke-b": PolicyTable("pt-spoke-b", [
            PolicyRule(100, "rt-inspect", destination_cidr=SENSITIVE),
            PolicyRule(200, "rt-inspect", source_cidr=DATABASE, protocol=TCP, source_ports="5432"),
            PolicyRule(1000, "rt-direct"),
        ]),
    }
    return TransitGateway(
        attachments={
            "spoke-a": Attachment("spoke-a", cidrs=(SPOKE_A,), policy_table="pt-spoke-a"),
            "spoke-b": Attachment("spoke-b", cidrs=(SPOKE_B,), policy_table="pt-spoke-b"),
            "inspection": Attachment("inspection", cidrs=(INSPECTION,), route_table="rt-post-inspection", inspection=True),
        },
        route_tables=_base_tables(), policy_tables=tables)


def policy_based_forward_only() -> TransitGateway:
    """The same design with the reverse rules forgotten on spoke B: the mistake the linter is for."""
    gateway = policy_based()
    gateway.policy_tables["pt-spoke-b"] = PolicyTable("pt-spoke-b", [PolicyRule(1000, "rt-direct")])
    return gateway


def inspect_everything() -> TransitGateway:
    """Destination-only workaround 1: both spokes use a route table whose default route is the inspection VPC."""
    return TransitGateway(
        attachments={
            "spoke-a": Attachment("spoke-a", cidrs=(SPOKE_A,), route_table="rt-inspect"),
            "spoke-b": Attachment("spoke-b", cidrs=(SPOKE_B,), route_table="rt-inspect"),
            "inspection": Attachment("inspection", cidrs=(INSPECTION,), route_table="rt-post-inspection", inspection=True),
        },
        route_tables=_base_tables())


def split_vpcs() -> TransitGateway:
    """Destination-only workaround 2: the sensitive subnet and the database move to VPCs of their own.

    Each gets an attachment whose route table sends everything to inspection, and the ordinary spokes get more
    specific routes for those two prefixes through inspection. Five attachments, and the port is still not a
    criterion: everything to the database VPC is inspected, not only TCP 5432.
    """
    ordinary = RouteTable("rt-ordinary", {SPOKE_A: "spoke-a", SPOKE_B: "spoke-b",
                                          SENSITIVE: "inspection", DATABASE: "inspection"})
    post = RouteTable("rt-post-inspection", {SPOKE_A: "spoke-a", SPOKE_B: "spoke-b",
                                             SENSITIVE: "spoke-a-sensitive", DATABASE: "spoke-b-database"})
    return TransitGateway(
        attachments={
            "spoke-a": Attachment("spoke-a", cidrs=("10.1.0.0/21", "10.1.8.0/23", "10.1.11.0/24", "10.1.12.0/22", "10.1.16.0/20", "10.1.32.0/19", "10.1.64.0/18", "10.1.128.0/17"), route_table="rt-ordinary"),
            "spoke-a-sensitive": Attachment("spoke-a-sensitive", cidrs=(SENSITIVE,), route_table="rt-inspect"),
            "spoke-b": Attachment("spoke-b", cidrs=("10.2.0.0/20", "10.2.16.0/22", "10.2.21.0/24", "10.2.22.0/23", "10.2.24.0/21", "10.2.32.0/19", "10.2.64.0/18", "10.2.128.0/17"), route_table="rt-ordinary"),
            "spoke-b-database": Attachment("spoke-b-database", cidrs=(DATABASE,), route_table="rt-inspect"),
            "inspection": Attachment("inspection", cidrs=(INSPECTION,), route_table="rt-post-inspection", inspection=True),
        },
        route_tables={"rt-ordinary": ordinary, "rt-inspect": RouteTable("rt-inspect", {"0.0.0.0/0": "inspection"}),
                      "rt-post-inspection": post})


# (description, packet, must be inspected)
FLOWS = [
    ("Web tier A to app tier B, HTTPS", Packet("10.1.1.10", "10.2.1.10", TCP, 40000, 443), False),
    ("App tier A to database B, PostgreSQL", Packet("10.1.1.10", "10.2.20.10", TCP, 40001, 5432), True),
    ("App tier A to database subnet B, metrics on TCP 9187", Packet("10.1.1.10", "10.2.20.10", TCP, 40002, 9187), False),
    ("Sensitive subnet A to app tier B, HTTPS", Packet("10.1.10.10", "10.2.1.10", TCP, 40003, 443), True),
    ("Sensitive subnet A to database B, PostgreSQL", Packet("10.1.10.10", "10.2.20.10", TCP, 40004, 5432), True),
    ("App tier B to sensitive subnet A, HTTPS", Packet("10.2.1.10", "10.1.10.10", TCP, 40005, 443), True),
    ("App tier B to web tier A, DNS over UDP", Packet("10.2.1.10", "10.1.1.10", UDP, 40006, 53), False),
    ("App tier A to app tier B, ICMP echo", Packet("10.1.1.10", "10.2.1.10", ICMP), False),
]

DESIGNS = {
    "Policy-based routing": policy_based,
    "Inspect everything": inspect_everything,
    "Split VPCs": split_vpcs,
}


def compare() -> list[dict]:
    rows = []
    for name, build in DESIGNS.items():
        gateway = build()
        results = []
        for description, packet, required in FLOWS:
            forward, back = gateway.trace(packet), gateway.trace(packet.reply())
            results.append({"flow": description, "required": required, "forward": forward.inspected, "reply": back.inspected,
                            "delivered": forward.delivered and back.delivered, "path": forward.path()})
        rows.append({
            "design": name,
            "attachments": len(gateway.attachments),
            "route_tables": len(gateway.route_tables),
            "policy_tables": len(gateway.policy_tables),
            "policy_entries": sum(len(t.rules) for t in gateway.policy_tables.values()),
            "delivered": sum(r["delivered"] for r in results),
            "symmetric": sum(r["forward"] == r["reply"] for r in results),
            "inspected_when_required": sum(r["forward"] and r["reply"] for r in results if r["required"]),
            "required": sum(r["required"] for r in results),
            "inspected_unnecessarily": sum(r["forward"] for r in results if not r["required"]),
            "flows": results,
        })
    return rows
