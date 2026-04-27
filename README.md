# AWS Managed Blockchain — Hyperledger Fabric Guide

A standalone beginner guide covering concepts, what we built, and the full flow.

---

## What is Blockchain? (Plain English)

A blockchain is a **shared, append-only ledger** — multiple parties can write records to it, but nobody can edit or delete past records.

```
Normal Database:              Blockchain Ledger:
─────────────────             ──────────────────────────────────
One owner controls it         All members share it equally
Admin can edit/delete         Nobody can alter history
You trust the company         You trust the cryptography
```

Each record is a **block** linked to the previous one via a cryptographic hash. Change one block → breaks the chain → instantly detectable.

---

## Hyperledger Fabric vs Public Blockchain

| | Public (Bitcoin/Ethereum) | Hyperledger Fabric |
|---|---|---|
| Who can join | Anyone | Invited members only |
| Who controls it | Nobody (decentralised) | Consortium / company |
| Speed | Slow | Fast |
| Privacy | Fully public | Private channels |
| Use case | Crypto, DeFi | Supply chain, finance, B2B |
| AWS service | Not offered | Amazon Managed Blockchain |

Fabric is **permissioned** — you control who joins, what they can see, and what they can do.

---

## Key Concepts

### Network
The blockchain itself. Multiple organisations join it. Has an **ordering service** that sequences all transactions.

### Member
One organisation's participation in the network. Each member has their own admin, certificates, and nodes.

### Peer Node
A server that runs the Fabric software, holds a copy of the ledger, and executes chaincode. Think of it like a database server.

### Channel
A **private sub-ledger** between specific members. Like a private chat within a group — only channel members see those transactions.

```
Network
├── Channel A  (Member 1 + Member 2 only)
│     └── Ledger A
└── Channel B  (All members)
      └── Ledger B
```

### Chaincode (Smart Contract)
Code deployed to the network that defines the **rules of the ledger**. Members invoke chaincode to read/write data.

```go
// Example chaincode functions
CreateAsset(id, owner, value)   // write a new record
TransferAsset(id, newOwner)     // update ownership
GetAsset(id)                    // read current state
GetHistory(id)                  // read full immutable history
```

### Certificate Authority (CA)
Issues digital certificates to members and their applications. Every transaction is signed with a certificate — this is how Fabric knows who did what.

### MSP (Membership Service Provider)
Manages identities and permissions. Defines who belongs to which organisation.

---

## Architecture of What We Built

```
Amazon Managed Blockchain (eu-west-1)
│
└── Network: test-fabric-network  (Hyperledger Fabric 2.2, STARTER)
      │   ID: n-UYCSP23XDFCILL7WGT5FT5QGOI
      │   Ordering endpoint: orderer.n-uycsp23xdfcill7wgt5ft5qgoi
      │                      .managedblockchain.eu-west-1.amazonaws.com:30001
      │
      └── Member: test-member  (our organisation)
            │   ID: m-BVVN3GAU5RDLFEHZQC5H7V5A44
            │   CA endpoint: ca.m-bvvn3gau5rdlfehzqc5h7v5a44
            │                .n-uycsp23xdfcill7wgt5ft5qgoi
            │                .managedblockchain.eu-west-1.amazonaws.com:30002
            │
            └── Peer Node: nd-WPK7SC23XFDB3CVQMIH2RCEFBY  (bc.t3.small)
                  Peer endpoint: nd-wpk7sc23xfdb3cvqmih2rcefby
                                 .m-bvvn3gau5rdlfehzqc5h7v5a44
                                 .n-uycsp23xdfcill7wgt5ft5qgoi
                                 .managedblockchain.eu-west-1.amazonaws.com:30003
```

---

## What We Did (CLI Steps)

### Step 1 — Create the Network + First Member
```bash
aws managedblockchain create-network \
  --name "test-fabric-network" \
  --description "Hyperledger Fabric experiment" \
  --framework HYPERLEDGER_FABRIC \
  --framework-version "2.2" \
  --framework-configuration '{"Fabric":{"Edition":"STARTER"}}' \
  --voting-policy '{"ApprovalThresholdPolicy":{"ThresholdPercentage":50,"ProposalDurationInHours":24,"ThresholdComparator":"GREATER_THAN_OR_EQUAL_TO"}}' \
  --member-configuration '{"Name":"test-member","FrameworkConfiguration":{"Fabric":{"AdminUsername":"testadmin","AdminPassword":"TestAdmin1!"}}}' \
  --region eu-west-1

# Returns:
# NetworkId: n-UYCSP23XDFCILL7WGT5FT5QGOI
# MemberId:  m-BVVN3GAU5RDLFEHZQC5H7V5A44
```

Takes ~20-30 minutes to reach AVAILABLE status.

### Step 2 — Check Network Status
```bash
aws managedblockchain get-network \
  --network-id n-UYCSP23XDFCILL7WGT5FT5QGOI \
  --region eu-west-1 \
  --query 'Network.{Status:Status,Endpoint:FrameworkAttributes.Fabric.OrderingServiceEndpoint}'
```

### Step 3 — Create a Peer Node
```bash
aws managedblockchain create-node \
  --network-id n-UYCSP23XDFCILL7WGT5FT5QGOI \
  --member-id m-BVVN3GAU5RDLFEHZQC5H7V5A44 \
  --node-configuration '{"InstanceType":"bc.t3.small","AvailabilityZone":"eu-west-1a"}' \
  --region eu-west-1

# Returns: NodeId: nd-WPK7SC23XFDB3CVQMIH2RCEFBY
```

### Step 4 — Check Node Status
```bash
aws managedblockchain get-node \
  --network-id n-UYCSP23XDFCILL7WGT5FT5QGOI \
  --member-id m-BVVN3GAU5RDLFEHZQC5H7V5A44 \
  --node-id nd-WPK7SC23XFDB3CVQMIH2RCEFBY \
  --region eu-west-1 \
  --query 'Node.{Status:Status,Endpoint:FrameworkAttributes.Fabric.PeerEndpoint}'
```

---

## Full Flow (What Comes After — Console + CLI)

Once the network and node are up, the complete flow to actually use the ledger:

### Step 5 — Create a Channel (AWS Console)
Go to: **AWS Console → Managed Blockchain → your network → Channels → Create channel**

- Channel name: `mychannel`
- Add your member to the channel
- This creates the private ledger

### Step 6 — Enroll Admin (EC2 inside VPC)
Fabric uses certificates for identity. You need to enroll your admin user with the CA:

```bash
# On an EC2 in the same VPC, install fabric-ca-client
fabric-ca-client enroll \
  -u https://testadmin:TestAdmin1!@<CA_ENDPOINT> \
  --tls.certfiles tls-cert.pem
```

### Step 7 — Join Channel
```bash
# Using peer CLI on EC2
peer channel join -b mychannel.block
```

### Step 8 — Install Chaincode
```bash
# Package and install chaincode (Go or Node.js)
peer lifecycle chaincode package basic.tar.gz \
  --path ./chaincode \
  --lang golang \
  --label basic_1.0

peer lifecycle chaincode install basic.tar.gz
```

### Step 9 — Invoke Transactions
```bash
# Create an asset
peer chaincode invoke \
  -C mychannel \
  -n basic \
  -c '{"function":"CreateAsset","Args":["asset1","Alice","100"]}'

# Transfer ownership
peer chaincode invoke \
  -C mychannel \
  -n basic \
  -c '{"function":"TransferAsset","Args":["asset1","Bob"]}'

# Query current state
peer chaincode query \
  -C mychannel \
  -n basic \
  -c '{"function":"GetAsset","Args":["asset1"]}'
# → {"ID":"asset1","Owner":"Bob","Value":"100"}

# Query full history (immutable)
peer chaincode query \
  -C mychannel \
  -n basic \
  -c '{"function":"GetHistory","Args":["asset1"]}'
# → [{"Owner":"Alice",...}, {"Owner":"Bob",...}]
```

---

## Transaction Flow Explained

```
Your App
   │
   │  invoke CreateAsset("car-001", "Alice")
   ▼
Peer Node  ──── simulates transaction ────► Chaincode
   │                                            │
   │  sends proposal to                         │ returns read/write set
   ▼                                            │
Ordering Service  ◄──────────────────────────────
   │
   │  orders + batches transactions into a block
   ▼
All Peer Nodes  ←── block distributed ──── validate + commit to ledger
   │
   ▼
Ledger updated — record is now IMMUTABLE
```

Every transaction goes through: **Propose → Order → Validate → Commit**. This is what makes it tamper-proof.

---

## STARTER vs STANDARD Edition

| | STARTER | STANDARD |
|---|---|---|
| Max members | 2 | 14 |
| Max peer nodes per member | 2 | 20 |
| Storage per node | 20 GB | 20 GB |
| Cost | ~$0.30/hr | ~$0.65/hr+ |
| Use case | Dev / experiments | Production |

---

## Cost Breakdown (This Experiment)

| Resource | Rate | Notes |
|---|---|---|
| Network (STARTER) | ~$0.30/hr | Ordering service |
| Peer node (bc.t3.small) | ~$0.18/hr | Per node |
| Storage | $0.10/GB-month | Minimal for experiment |
| **Total** | **~$0.48/hr** | ~$1 for 2hr experiment |

---

## Cleanup
```bash
# 1. Delete peer node
aws managedblockchain delete-node \
  --network-id n-UYCSP23XDFCILL7WGT5FT5QGOI \
  --member-id m-BVVN3GAU5RDLFEHZQC5H7V5A44 \
  --node-id nd-WPK7SC23XFDB3CVQMIH2RCEFBY \
  --region eu-west-1

# 2. Delete member
aws managedblockchain delete-member \
  --network-id n-UYCSP23XDFCILL7WGT5FT5QGOI \
  --member-id m-BVVN3GAU5RDLFEHZQC5H7V5A44 \
  --region eu-west-1

# 3. Network auto-deletes when last member is removed
# Verify:
aws managedblockchain list-networks --region eu-west-1
```

---

## Script Usage (`blockchain/setup.py`)

A Python script covering the full lifecycle — create, status check, and cleanup.

```bash
# Create everything from scratch (~30 min)
uv run python blockchain/setup.py --create

# Check status of live resources
uv run python blockchain/setup.py --status

# Cleanup everything (delete node → member → network)
uv run python blockchain/setup.py --cleanup
```

### Live Status Output (from our experiment)

```
📊 Current Status
============================================================
Network  : test-fabric-network
  ID     : n-UYCSP23XDFCILL7WGT5FT5QGOI
  Status : AVAILABLE
  Edition: STARTER
  Orderer: orderer.n-uycsp23xdfcill7wgt5ft5qgoi.managedblockchain.eu-west-1.amazonaws.com:30001

Member   : test-member
  ID     : m-BVVN3GAU5RDLFEHZQC5H7V5A44
  Status : AVAILABLE
  CA     : ca.m-bvvn3gau5rdlfehzqc5h7v5a44.n-uycsp23xdfcill7wgt5ft5qgoi.managedblockchain.eu-west-1.amazonaws.com:30002

Peer Node: nd-WPK7SC23XFDB3CVQMIH2RCEFBY
  Status : AVAILABLE
  Type   : bc.t3.small
  Endpoint: nd-wpk7sc23xfdb3cvqmih2rcefby.m-bvvn3gau5rdlfehzqc5h7v5a44.n-uycsp23xdfcill7wgt5ft5qgoi.managedblockchain.eu-west-1.amazonaws.com:30003
============================================================
```

> Note: `.ids.json` is gitignored — it stores your live resource IDs locally after `--create`.

---

## Key Takeaways

- Hyperledger Fabric is **permissioned** — you control who joins
- Every transaction is **signed with a certificate** — full audit trail
- Data is **append-only** — history can never be altered
- **Channels** give privacy within a shared network
- **Chaincode** is the business logic — runs on peer nodes
- AWS Managed Blockchain handles the infrastructure — you focus on chaincode
- Full chaincode deployment requires **Fabric CLI tools on an EC2** inside the VPC
- Network creation takes ~20-30 min, node creation ~5 min
