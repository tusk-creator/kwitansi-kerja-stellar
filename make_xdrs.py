#!/usr/bin/env python3
"""Generate signed testnet XDRs for browser-side submission.

VM egress blocks POST to Horizon, so transactions are signed here and
submitted from a browser (lab.stellar.org / fetch). Sequence numbers are
read live via GET. Run immediately before browser submission.
Outputs xdrs.json with ordered steps and wait instructions.
"""
import hashlib, json, time
from stellar_sdk import (Account, Asset, Claimant, ClaimPredicate, Keypair,
                         Network, TransactionBuilder)
from stellar_sdk import ClaimClaimableBalance, CreateClaimableBalance, ManageData
from main import horizon_get, load_or_create_keys

employer, worker = load_or_create_keys()
seq = {kp.public_key: int(horizon_get(f"/accounts/{kp.public_key}")["sequence"])
       for kp in (employer, worker)}
now = int(time.time())
steps = []


def build(kp, ops, memo, label, wait_before=0, expect="success"):
    acct = Account(kp.public_key, seq[kp.public_key])
    b = TransactionBuilder(acct, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=1000)
    for op in ops:
        b.append_operation(op)
    b.add_text_memo(memo[:28])
    tx = b.set_timeout(3600).build()
    tx.sign(kp)
    seq[kp.public_key] += 1  # consumed even if op fails on-ledger
    steps.append({"label": label, "wait_before_seconds": wait_before,
                  "expect": expect, "xdr": tx.to_xdr(),
                  "tx_hash": tx.hash().hex()})
    return tx


# Milestone 1: review window 150s, deadline +2h
deadline1 = now + 7200
worker_pred = ClaimPredicate.predicate_and(
    ClaimPredicate.predicate_not(ClaimPredicate.predicate_before_relative_time(150)),
    ClaimPredicate.predicate_before_absolute_time(deadline1))
employer_pred = ClaimPredicate.predicate_not(
    ClaimPredicate.predicate_before_absolute_time(deadline1))
# CB id is deterministic: sha256 of (tx hash + op index) per CAP-23; compute after build
tx1 = build(employer, [CreateClaimableBalance(asset=Asset.native(), amount="25",
      claimants=[Claimant(worker.public_key, worker_pred),
                 Claimant(employer.public_key, employer_pred)])],
      "kwitansi:milestone-lock", "1-lock-milestone1")
cb1 = tx1.transaction.get_claimable_balance_id(0)
steps[-1]["claimable_balance_id"] = cb1

build(worker, [ClaimClaimableBalance(balance_id=cb1)], "kwitansi:claim-early",
      "2-early-claim-must-fail", expect="op-failure")
proof = "Desain logo UMKM selesai, file final diserahkan 29 Des 2026 (fixture demo)"
digest = hashlib.sha256(proof.encode()).hexdigest()
build(worker, [ManageData(data_name="kwitansi:m1", data_value=digest.encode())],
      "kwitansi:proof:m1", "3-anchor-proof")
build(worker, [ClaimClaimableBalance(balance_id=cb1)], "kwitansi:claim",
      "4-claim-after-review", wait_before=170)

# Milestone 2: deadline +240s from now, employer reclaim after
deadline2 = now + 240
wp2 = ClaimPredicate.predicate_before_absolute_time(deadline2)
ep2 = ClaimPredicate.predicate_not(ClaimPredicate.predicate_before_absolute_time(deadline2))
tx2 = build(employer, [CreateClaimableBalance(asset=Asset.native(), amount="10",
      claimants=[Claimant(worker.public_key, wp2),
                 Claimant(employer.public_key, ep2)])],
      "kwitansi:milestone2-lock", "5-lock-milestone2")
cb2 = tx2.transaction.get_claimable_balance_id(0)
steps[-1]["claimable_balance_id"] = cb2
build(worker, [ClaimClaimableBalance(balance_id=cb2)], "kwitansi:claim-late",
      "6-late-claim-must-fail", wait_before=260, expect="op-failure")
build(employer, [ClaimClaimableBalance(balance_id=cb2)], "kwitansi:reclaim",
      "7-employer-reclaim")

out = {"generated_at_epoch": now, "employer": employer.public_key,
       "worker": worker.public_key, "proof_sha256": digest, "steps": steps}
json.dump(out, open("xdrs.json", "w"), indent=2)
print(json.dumps({k: v for k, v in out.items() if k != "steps"}, indent=2))
for s in steps:
    print(s["label"], s["tx_hash"], "wait", s["wait_before_seconds"], s["expect"])
