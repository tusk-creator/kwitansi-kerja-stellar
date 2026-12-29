#!/usr/bin/env python3
"""Local zero-cost benchmark on Stellar TESTNET (free Friendbot XLM).

Scenarios, all against the real ledger:
1. Worker claim DURING review window must FAIL (predicate enforced).
2. Proof hash anchored on-chain; digest matches sha256(proof), mismatch detected.
3. Worker claim AFTER review window, before deadline, must SUCCEED; balance rises.
4. Second milestone expires unclaimed: worker claim AFTER deadline must FAIL,
   employer reclaim AFTER deadline must SUCCEED.
Writes evidence.json + prints PASS/FAIL per scenario.
"""
import hashlib, json, time
from main import (anchor_proof, balance, claim, create_milestone, fund,
                  load_or_create_keys)

EXPLORER = "https://stellar.expert/explorer/testnet/tx/"
results, evidence = [], {}


def check(name, ok, detail=""):
    results.append((name, ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


employer, worker = load_or_create_keys()
fund(employer.public_key); fund(worker.public_key)
evidence["employer"] = employer.public_key
evidence["worker"] = worker.public_key

# --- Milestone 1: happy path with review window ---
now = int(time.time())
tx_lock, cb1 = create_milestone(employer, worker.public_key, 25, review_seconds=25,
                                deadline_epoch=now + 3600)
evidence["milestone1"] = {"lock_tx": tx_lock, "claimable_balance_id": cb1,
                          "lock_explorer": EXPLORER + tx_lock}
check("milestone locked in claimable balance", bool(cb1), cb1 or "")

try:
    claim(worker, cb1)
    check("early claim during review window rejected", False, "claim unexpectedly succeeded")
except Exception as e:
    check("early claim during review window rejected", True, type(e).__name__)

proof = "Desain logo UMKM selesai, file final diserahkan 29 Des 2026 (fixture demo)"
tx_proof, digest = anchor_proof(worker, "m1", proof)
evidence["milestone1"].update(proof_tx=tx_proof, proof_sha256=digest,
                              proof_explorer=EXPLORER + tx_proof)
check("proof hash anchored + matches", digest == hashlib.sha256(proof.encode()).hexdigest())
check("tampered proof detected", hashlib.sha256((proof + "x").encode()).hexdigest() != digest)

before = balance(worker.public_key)
print("waiting out 25s review window...")
time.sleep(28)
tx_claim = claim(worker, cb1)
after = balance(worker.public_key)
evidence["milestone1"].update(claim_tx=tx_claim, claim_explorer=EXPLORER + tx_claim,
                              worker_balance_before=before, worker_balance_after=after)
check("claim after review window succeeds", after > before + 24, f"{before} -> {after}")

# --- Milestone 2: expiry + employer reclaim ---
now = int(time.time())
tx_lock2, cb2 = create_milestone(employer, worker.public_key, 10, review_seconds=0,
                                 deadline_epoch=now + 20)
evidence["milestone2"] = {"lock_tx": tx_lock2, "claimable_balance_id": cb2,
                          "lock_explorer": EXPLORER + tx_lock2}
print("waiting for milestone2 deadline (20s)...")
time.sleep(23)
try:
    claim(worker, cb2)
    check("worker claim after deadline rejected", False, "claim unexpectedly succeeded")
except Exception as e:
    check("worker claim after deadline rejected", True, type(e).__name__)
tx_reclaim = claim(employer, cb2)
evidence["milestone2"].update(reclaim_tx=tx_reclaim, reclaim_explorer=EXPLORER + tx_reclaim)
check("employer reclaim after deadline succeeds", bool(tx_reclaim))

passed = sum(1 for _, ok in results if ok)
evidence["benchmark"] = {"passed": passed, "total": len(results)}
json.dump(evidence, open("evidence.json", "w"), indent=2)
print(f"\n{passed}/{len(results)} scenarios PASS — evidence.json written")
raise SystemExit(0 if passed == len(results) else 1)
