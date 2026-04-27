"""
AWS Managed Blockchain — Hyperledger Fabric Experiment
Covers: create network → create node → check status → cleanup

Usage:
    python blockchain/setup.py --create    # create network + member + node
    python blockchain/setup.py --status    # check status of all resources
    python blockchain/setup.py --cleanup   # delete node → member → network
"""
import boto3
import json
import time
import argparse

REGION = "eu-west-1"
NETWORK_NAME = "test-fabric-network"
MEMBER_NAME = "test-member"

client = boto3.client("managedblockchain", region_name=REGION)


# ── HELPERS ───────────────────────────────────────────────────────────────────

def wait_for_status(resource_type, check_fn, target_status, timeout_min=30):
    """Poll until resource reaches target status."""
    print(f"  Waiting for {resource_type} to become {target_status}...", end="", flush=True)
    deadline = time.time() + timeout_min * 60
    while time.time() < deadline:
        status = check_fn()
        if status == target_status:
            print(f" {target_status}")
            return True
        print(".", end="", flush=True)
        time.sleep(30)
    print(f" TIMEOUT after {timeout_min} min")
    return False


def save_ids(network_id, member_id, node_id=None):
    """Save resource IDs to a local file for reuse."""
    data = {"network_id": network_id, "member_id": member_id, "node_id": node_id}
    with open("blockchain/.ids.json", "w") as f:
        json.dump(data, f, indent=2)
    print(f"  IDs saved to blockchain/.ids.json")


def load_ids():
    """Load previously saved resource IDs."""
    try:
        with open("blockchain/.ids.json") as f:
            return json.load(f)
    except FileNotFoundError:
        print("  No saved IDs found. Run --create first.")
        return None


# ── CREATE ────────────────────────────────────────────────────────────────────

def create_network():
    print("\n🔗 Creating Hyperledger Fabric network...")
    resp = client.create_network(
        Name=NETWORK_NAME,
        Description="Hyperledger Fabric experiment",
        Framework="HYPERLEDGER_FABRIC",
        FrameworkVersion="2.2",
        FrameworkConfiguration={"Fabric": {"Edition": "STARTER"}},
        VotingPolicy={
            "ApprovalThresholdPolicy": {
                "ThresholdPercentage": 50,
                "ProposalDurationInHours": 24,
                "ThresholdComparator": "GREATER_THAN_OR_EQUAL_TO"
            }
        },
        MemberConfiguration={
            "Name": MEMBER_NAME,
            "FrameworkConfiguration": {
                "Fabric": {
                    "AdminUsername": "testadmin",
                    "AdminPassword": "TestAdmin1!"
                }
            }
        }
    )
    network_id = resp["NetworkId"]
    member_id = resp["MemberId"]
    print(f"  Network ID : {network_id}")
    print(f"  Member ID  : {member_id}")

    # Wait for network
    wait_for_status(
        "network",
        lambda: client.get_network(NetworkId=network_id)["Network"]["Status"],
        "AVAILABLE",
        timeout_min=35
    )

    # Wait for member
    wait_for_status(
        "member",
        lambda: client.get_member(NetworkId=network_id, MemberId=member_id)["Member"]["Status"],
        "AVAILABLE",
        timeout_min=10
    )

    return network_id, member_id


def create_node(network_id, member_id):
    print("\n🖥️  Creating peer node...")
    resp = client.create_node(
        NetworkId=network_id,
        MemberId=member_id,
        NodeConfiguration={
            "InstanceType": "bc.t3.small",
            "AvailabilityZone": f"{REGION}a"
        }
    )
    node_id = resp["NodeId"]
    print(f"  Node ID    : {node_id}")

    wait_for_status(
        "node",
        lambda: client.get_node(
            NetworkId=network_id, MemberId=member_id, NodeId=node_id
        )["Node"]["Status"],
        "AVAILABLE",
        timeout_min=10
    )
    return node_id


def create_all():
    network_id, member_id = create_network()
    node_id = create_node(network_id, member_id)
    save_ids(network_id, member_id, node_id)
    print_status(network_id, member_id, node_id)


# ── STATUS ────────────────────────────────────────────────────────────────────

def print_status(network_id=None, member_id=None, node_id=None):
    if not network_id:
        ids = load_ids()
        if not ids:
            return
        network_id = ids["network_id"]
        member_id = ids["member_id"]
        node_id = ids.get("node_id")

    print("\n📊 Current Status\n" + "=" * 60)

    net = client.get_network(NetworkId=network_id)["Network"]
    print(f"Network  : {net['Name']}")
    print(f"  ID     : {network_id}")
    print(f"  Status : {net['Status']}")
    print(f"  Edition: {net['FrameworkAttributes']['Fabric']['Edition']}")
    print(f"  Orderer: {net['FrameworkAttributes']['Fabric'].get('OrderingServiceEndpoint', 'N/A')}")

    mem = client.get_member(NetworkId=network_id, MemberId=member_id)["Member"]
    print(f"\nMember   : {mem['Name']}")
    print(f"  ID     : {member_id}")
    print(f"  Status : {mem['Status']}")
    print(f"  CA     : {mem['FrameworkAttributes']['Fabric'].get('CaEndpoint', 'N/A')}")

    if node_id:
        node = client.get_node(
            NetworkId=network_id, MemberId=member_id, NodeId=node_id
        )["Node"]
        print(f"\nPeer Node: {node_id}")
        print(f"  Status : {node['Status']}")
        print(f"  Type   : {node['InstanceType']}")
        print(f"  Endpoint: {node['FrameworkAttributes']['Fabric'].get('PeerEndpoint', 'N/A')}")

    print("=" * 60)


# ── CLEANUP ───────────────────────────────────────────────────────────────────

def cleanup():
    ids = load_ids()
    if not ids:
        return

    network_id = ids["network_id"]
    member_id = ids["member_id"]
    node_id = ids.get("node_id")

    print("\n🗑️  Cleaning up resources...")

    # Delete node first
    if node_id:
        print(f"  Deleting node {node_id}...")
        try:
            client.delete_node(
                NetworkId=network_id,
                MemberId=member_id,
                NodeId=node_id
            )
            wait_for_status(
                "node deletion",
                lambda: _get_node_status(network_id, member_id, node_id),
                "DELETED",
                timeout_min=10
            )
        except client.exceptions.ResourceNotFoundException:
            print("  Node already deleted")

    # Delete member (network auto-deletes when last member is removed)
    print(f"  Deleting member {member_id}...")
    try:
        client.delete_member(NetworkId=network_id, MemberId=member_id)
        wait_for_status(
            "member deletion",
            lambda: _get_member_status(network_id, member_id),
            "DELETED",
            timeout_min=10
        )
    except client.exceptions.ResourceNotFoundException:
        print("  Member already deleted")

    print("  ✅ Cleanup complete — network will auto-delete with last member")

    # Verify network gone
    time.sleep(30)
    networks = client.list_networks(Region=REGION)["Networks"]
    remaining = [n for n in networks if n["Id"] == network_id]
    if not remaining:
        print("  ✅ Network deleted")
    else:
        print(f"  Network status: {remaining[0]['Status']}")


def _get_node_status(network_id, member_id, node_id):
    try:
        return client.get_node(
            NetworkId=network_id, MemberId=member_id, NodeId=node_id
        )["Node"]["Status"]
    except client.exceptions.ResourceNotFoundException:
        return "DELETED"


def _get_member_status(network_id, member_id):
    try:
        return client.get_member(
            NetworkId=network_id, MemberId=member_id
        )["Member"]["Status"]
    except client.exceptions.ResourceNotFoundException:
        return "DELETED"


# ── MAIN ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hyperledger Fabric on AWS Managed Blockchain")
    parser.add_argument("--create",  action="store_true", help="Create network + member + node")
    parser.add_argument("--status",  action="store_true", help="Show status of all resources")
    parser.add_argument("--cleanup", action="store_true", help="Delete all resources")
    args = parser.parse_args()

    if args.create:
        create_all()
    elif args.status:
        print_status()
    elif args.cleanup:
        cleanup()
    else:
        parser.print_help()
