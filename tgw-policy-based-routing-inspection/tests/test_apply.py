"""The applier against botocore's Stubber, which validates every request and response against the EC2 API model
of the pinned release. No AWS account is involved."""
import boto3
import pytest
from botocore.stub import Stubber

from tgwpbr.apply import Applier, CutoverError
from tgwpbr.designs import policy_based

TGW, ATT, RTB, PTB = "tgw-0bc994abffEXAMPLE", "tgw-attach-0def6EXAMPLE1", "tgw-rtb-0a823edbdeEXAMPLE", "tgw-ptb-0ca78a549EXAMPLE"
IDS = {"rt-inspect": "tgw-rtb-0inspect0000000001", "rt-direct": "tgw-rtb-0direct00000000001"}
FILTER = [{"Name": "transit-gateway-attachment-id", "Values": [ATT]}]


@pytest.fixture
def client():
    return boto3.client("ec2", region_name="eu-west-1", aws_access_key_id="testing", aws_secret_access_key="testing")


def entry(number, rule, target):
    return {"TransitGatewayPolicyTableEntry": {"PolicyRuleNumber": number, "PolicyRule": rule, "TargetRouteTableId": target, "State": "active"}}


def test_operations_exist_in_the_pinned_release(client):
    names = client.meta.service_model.operation_names
    for operation in ("CreateTransitGatewayPolicyTable", "CreateTransitGatewayPolicyTableEntry", "ModifyTransitGatewayPolicyTableEntry",
                      "DeleteTransitGatewayPolicyTableEntry", "GetTransitGatewayPolicyTableEntries", "AssociateTransitGatewayPolicyTable",
                      "DisassociateTransitGatewayPolicyTable", "GetTransitGatewayPolicyTableAssociations"):
        assert operation in names
    shape = client.meta.service_model.operation_model("CreateTransitGatewayPolicyTableEntry").input_shape
    assert set(shape.required_members) == {"TransitGatewayPolicyTableId", "PolicyRuleNumber", "TargetRouteTableId"}
    assert set(shape.members["PolicyRule"].members) >= {"SourceCidrBlock", "SourcePortRange", "DestinationCidrBlock", "DestinationPortRange", "Protocol"}
    assert shape.members["PolicyRuleNumber"].type_name == "string"


def test_create_table_sends_entries_in_rule_order(client):
    table = policy_based().policy_tables["pt-spoke-a"]
    with Stubber(client) as stub:
        stub.add_response("create_transit_gateway_policy_table",
                          {"TransitGatewayPolicyTable": {"TransitGatewayPolicyTableId": PTB, "TransitGatewayId": TGW, "State": "pending"}},
                          {"TransitGatewayId": TGW, "TagSpecifications": [{"ResourceType": "transit-gateway-policy-table", "Tags": [{"Key": "Name", "Value": "pt-spoke-a"}]}]})
        expected = [("100", {"SourceCidrBlock": "10.1.10.0/24"}, IDS["rt-inspect"]),
                    ("200", {"DestinationCidrBlock": "10.2.20.0/24", "Protocol": "6", "DestinationPortRange": "5432"}, IDS["rt-inspect"]),
                    ("1000", {}, IDS["rt-direct"])]
        for number, rule, target in expected:
            stub.add_response("create_transit_gateway_policy_table_entry", entry(number, rule, target),
                              {"TransitGatewayPolicyTableId": PTB, "PolicyRuleNumber": number, "PolicyRule": rule, "TargetRouteTableId": target})
        assert Applier(client).create_table(TGW, table, IDS) == PTB
        stub.assert_no_pending_responses()


def test_create_table_refuses_unknown_route_table(client):
    with pytest.raises(ValueError):
        Applier(client).create_table(TGW, policy_based().policy_tables["pt-spoke-a"], {"rt-direct": "x"})


def association(state):
    return {"Associations": [{"TransitGatewayAttachmentId": ATT, "ResourceType": "vpc", "State": state}]}


def test_cut_over_swaps_the_association(client):
    with Stubber(client) as stub:
        stub.add_response("disassociate_transit_gateway_route_table", {"Association": {"TransitGatewayRouteTableId": RTB, "TransitGatewayAttachmentId": ATT, "State": "disassociating"}},
                          {"TransitGatewayRouteTableId": RTB, "TransitGatewayAttachmentId": ATT})
        stub.add_response("get_transit_gateway_route_table_associations", association("disassociating"), {"TransitGatewayRouteTableId": RTB, "Filters": FILTER})
        stub.add_response("get_transit_gateway_route_table_associations", {"Associations": []}, {"TransitGatewayRouteTableId": RTB, "Filters": FILTER})
        stub.add_response("associate_transit_gateway_policy_table", {"Association": {"TransitGatewayPolicyTableId": PTB, "TransitGatewayAttachmentId": ATT, "State": "associating"}},
                          {"TransitGatewayPolicyTableId": PTB, "TransitGatewayAttachmentId": ATT})
        stub.add_response("get_transit_gateway_policy_table_associations", association("associating"), {"TransitGatewayPolicyTableId": PTB, "Filters": FILTER})
        stub.add_response("get_transit_gateway_policy_table_associations", association("associated"), {"TransitGatewayPolicyTableId": PTB, "Filters": FILTER})
        Applier(client, sleep=lambda _: None).cut_over(ATT, RTB, PTB)
        stub.assert_no_pending_responses()


def test_cut_over_restores_the_route_table_when_association_fails(client):
    with Stubber(client) as stub:
        stub.add_response("disassociate_transit_gateway_route_table", {"Association": {"TransitGatewayRouteTableId": RTB, "TransitGatewayAttachmentId": ATT, "State": "disassociating"}})
        stub.add_response("get_transit_gateway_route_table_associations", {"Associations": []})
        stub.add_client_error("associate_transit_gateway_policy_table", "IncorrectState", "attachment is not available")
        stub.add_response("associate_transit_gateway_route_table", {"Association": {"TransitGatewayRouteTableId": RTB, "TransitGatewayAttachmentId": ATT, "State": "associating"}},
                          {"TransitGatewayRouteTableId": RTB, "TransitGatewayAttachmentId": ATT})
        with pytest.raises(CutoverError) as raised:
            Applier(client, sleep=lambda _: None).cut_over(ATT, RTB, PTB)
        assert raised.value.rolled_back is True
        stub.assert_no_pending_responses()


def test_cut_over_reports_when_the_route_table_cannot_be_restored(client):
    with Stubber(client) as stub:
        stub.add_response("disassociate_transit_gateway_route_table", {"Association": {"TransitGatewayRouteTableId": RTB, "TransitGatewayAttachmentId": ATT, "State": "disassociating"}})
        stub.add_response("get_transit_gateway_route_table_associations", {"Associations": []})
        stub.add_client_error("associate_transit_gateway_policy_table", "IncorrectState", "attachment is not available")
        stub.add_client_error("associate_transit_gateway_route_table", "IncorrectState", "attachment is not available")
        with pytest.raises(CutoverError) as raised:
            Applier(client, sleep=lambda _: None).cut_over(ATT, RTB, PTB)
        assert raised.value.rolled_back is False


def test_cut_over_times_out_and_rolls_back(client):
    with Stubber(client) as stub:
        stub.add_response("disassociate_transit_gateway_route_table", {"Association": {"TransitGatewayRouteTableId": RTB, "TransitGatewayAttachmentId": ATT, "State": "disassociating"}})
        stub.add_response("get_transit_gateway_route_table_associations", {"Associations": []})
        stub.add_response("associate_transit_gateway_policy_table", {"Association": {"TransitGatewayPolicyTableId": PTB, "TransitGatewayAttachmentId": ATT, "State": "associating"}})
        stub.add_response("get_transit_gateway_policy_table_associations", association("associating"))
        stub.add_response("associate_transit_gateway_route_table", {"Association": {"TransitGatewayRouteTableId": RTB, "TransitGatewayAttachmentId": ATT, "State": "associating"}})
        with pytest.raises(CutoverError) as raised:
            Applier(client, sleep=lambda _: None, timeout_seconds=0).cut_over(ATT, RTB, PTB)
        assert raised.value.rolled_back is True
