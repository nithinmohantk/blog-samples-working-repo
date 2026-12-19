"""Applies a policy table to a transit gateway attachment with boto3, in an order that limits the cutover gap.

An attachment cannot have a route table and a policy table at once, so there is a moment with neither. The
order here creates and fills the policy table first, then swaps the association, and puts the route table back
if the swap fails.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from botocore.exceptions import ClientError

from .model import PolicyTable

log = logging.getLogger("tgwpbr.apply")


class CutoverError(RuntimeError):
    """The association could not be swapped. `rolled_back` says whether the route table is associated again."""

    def __init__(self, message: str, rolled_back: bool):
        super().__init__(message)
        self.rolled_back = rolled_back


@dataclass
class Applier:
    ec2: object                      # a boto3 EC2 client
    poll_seconds: float = 2.0
    timeout_seconds: float = 120.0
    sleep: object = time.sleep

    def create_table(self, transit_gateway_id: str, table: PolicyTable, route_table_ids: dict[str, str]) -> str:
        """Creates the policy table and its entries, catch-all last so that a partial table is never associated."""
        missing = {r.target_route_table for r in table.rules} - set(route_table_ids)
        if missing:
            raise ValueError(f"no route table id for {sorted(missing)}")
        created = self.ec2.create_transit_gateway_policy_table(
            TransitGatewayId=transit_gateway_id,
            TagSpecifications=[{"ResourceType": "transit-gateway-policy-table", "Tags": [{"Key": "Name", "Value": table.name}]}])
        table_id = created["TransitGatewayPolicyTable"]["TransitGatewayPolicyTableId"]
        for rule in sorted((r for r in table.rules if not r.system_managed), key=lambda r: r.number):
            self.ec2.create_transit_gateway_policy_table_entry(
                TransitGatewayPolicyTableId=table_id, PolicyRuleNumber=str(rule.number),
                PolicyRule=rule.request(), TargetRouteTableId=route_table_ids[rule.target_route_table])
            log.info("entry %s created in %s", rule.number, table_id)
        return table_id

    def _wait(self, describe, done, what: str) -> None:
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            if done(describe()):
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"timed out waiting for {what}")
            self.sleep(self.poll_seconds)

    def _route_table_states(self, route_table_id: str, attachment_id: str) -> list[str]:
        response = self.ec2.get_transit_gateway_route_table_associations(
            TransitGatewayRouteTableId=route_table_id,
            Filters=[{"Name": "transit-gateway-attachment-id", "Values": [attachment_id]}])
        return [a["State"] for a in response["Associations"]]

    def _policy_table_states(self, table_id: str, attachment_id: str) -> list[str]:
        response = self.ec2.get_transit_gateway_policy_table_associations(
            TransitGatewayPolicyTableId=table_id,
            Filters=[{"Name": "transit-gateway-attachment-id", "Values": [attachment_id]}])
        return [a["State"] for a in response["Associations"]]

    def cut_over(self, attachment_id: str, route_table_id: str, policy_table_id: str) -> None:
        """Replaces the route table association of an attachment with a policy table association."""
        self.ec2.disassociate_transit_gateway_route_table(
            TransitGatewayRouteTableId=route_table_id, TransitGatewayAttachmentId=attachment_id)
        self._wait(lambda: self._route_table_states(route_table_id, attachment_id),
                   lambda states: not states or all(s == "disassociated" for s in states), "route table disassociation")
        try:
            self.ec2.associate_transit_gateway_policy_table(
                TransitGatewayPolicyTableId=policy_table_id, TransitGatewayAttachmentId=attachment_id)
            self._wait(lambda: self._policy_table_states(policy_table_id, attachment_id),
                       lambda states: states == ["associated"], "policy table association")
        except (ClientError, TimeoutError) as error:
            log.error("policy table association failed: %s; restoring the route table", error)
            try:
                self.ec2.associate_transit_gateway_route_table(
                    TransitGatewayRouteTableId=route_table_id, TransitGatewayAttachmentId=attachment_id)
            except ClientError as restore_error:
                raise CutoverError(f"association failed and the route table could not be restored: {restore_error}", False) from error
            raise CutoverError(f"association failed, route table restored: {error}", True) from error
