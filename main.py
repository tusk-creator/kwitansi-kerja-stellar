#!/usr/bin/env python3
"""Kwitansi Kerja Stellar — milestone escrow without a smart contract.

Wild mechanism: Stellar's native claimable balances ARE the escrow.
- Employer locks milestone funds in a claimable balance.
- Worker claimant predicate: claimable only AFTER a proof-review window
  and BEFORE the milestone deadline (AND predicate, enforced by the ledger).
- Employer claimant predicate: reclaimable only AFTER the deadline.
- Work-proof hash is anchored on-chain (manage-data + memo) before claim,
  so every paid milestone leaves a public, timestamped work receipt —
  an income-history signal gig workers can show, without revealing salary.

No Soroban, no Rust, no custom contract to audit: the ledger enforces it.
Testnet only in this demo. AI disclosure: built with AI coding assistance.
"""
import hashlib, json, os, subprocess, time, urllib.request

from stellar_sdk import (Account, Asset, Claimant, ClaimPredicate, Keypair, Network,
                         Server, TransactionBuilder)
from stellar_sdk.exceptions import NotFoundError

HORIZON = "https://horizon-testnet.stellar.org"
server = Server(HORIZON)
HERE = os.path.dirname(os.path.abspath(__file__))



def horizon_get(path):
    out = subprocess.run(["curl","-s","-m","30",HORIZON+path],capture_output=True,text=True,timeout=40)
    return json.loads(out.stdout)

def horizon_post_tx(xdr):
    out = subprocess.run(["curl","-s","-m","60","-X","POST",HORIZON+"/transactions",
                          "--data-urlencode",f"tx={xdr}"],capture_output=True,text=True,timeout=70)
    return json.loads(out.stdout)

class Acct:
    def __init__(self, pub, seq): self.account_id=pub; self.sequence=seq
    def increment_sequence_number(self): self.sequence+=1

def fund(pub):
    if horizon_get(f"/accounts/{pub}").get("id"):
        return
    if True:
        req = urllib.request.Request(f"https://friendbot.stellar.org/?addr={pub}",
                                     headers={"User-Agent": "Mozilla/5.0"})
        urllib.request.urlopen(req, timeout=30).read()
        for _ in range(30):
            if horizon_get(f"/accounts/{pub}").get("id"): return
            time.sleep(2)
        raise RuntimeError("friendbot funding timeout")


def load_or_create_keys():
    path = os.path.join(HERE, ".env")
    keys = {}
    if os.path.exists(path):
        for line in open(path):
            if "=" in line:
                k, v = line.strip().split("=", 1); keys[k] = v
    changed = False
    for name in ("EMPLOYER", "WORKER"):
        if name not in keys:
            keys[name] = Keypair.random().secret; changed = True
    if changed:
        with open(path, "w") as f:
            for k, v in keys.items():
                f.write(f"{k}={v}\n")
        os.chmod(path, 0o600)
    return Keypair.from_secret(keys["EMPLOYER"]), Keypair.from_secret(keys["WORKER"])


def submit(kp, ops, memo=None):
    last = None
    for attempt in range(6):
        try:
            acct = Account(kp.public_key, int(horizon_get(f'/accounts/{kp.public_key}')['sequence']))
            b = TransactionBuilder(acct, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=1000)
            for op in ops:
                b.append_operation(op)
            if memo:
                b.add_text_memo(memo[:28])
            tx = b.set_timeout(120).build()
            tx.sign(kp)
            resp = horizon_post_tx(tx.to_xdr())
            if not resp.get("successful"):
                raise RuntimeError(json.dumps(resp)[:400])
            return resp
        except Exception as e:
            last = e
            if "tx_bad_seq" not in str(e) and attempt >= 2 and "Connection" not in type(e).__name__ and "Timeout" not in type(e).__name__:
                raise
            print(f"submit retry {attempt+1}: {type(e).__name__}")
            time.sleep(6)
    raise last


def create_milestone(employer, worker_pub, amount_xlm, review_seconds, deadline_epoch):
    """Lock funds: worker after review window & before deadline; employer after deadline."""
    from stellar_sdk import CreateClaimableBalance
    worker_pred = ClaimPredicate.predicate_and(
        ClaimPredicate.predicate_not(ClaimPredicate.predicate_before_relative_time(review_seconds)),
        ClaimPredicate.predicate_before_absolute_time(deadline_epoch),
    )
    employer_pred = ClaimPredicate.predicate_not(
        ClaimPredicate.predicate_before_absolute_time(deadline_epoch))
    op = CreateClaimableBalance(
        asset=Asset.native(), amount=str(amount_xlm),
        claimants=[Claimant(worker_pub, worker_pred), Claimant(employer.public_key, employer_pred)])
    resp = submit(employer, [op], memo="kwitansi:milestone-lock")
    # claimable balance id = sha256(tx_hash + op_index) style; fetch from Horizon effects
    effects = horizon_get(f"/transactions/{resp['hash']}/effects?limit=50")
    cb_id = None
    for e in effects["_embedded"]["records"]:
        if e["type"] == "claimable_balance_created":
            cb_id = e["balance_id"]
    return resp["hash"], cb_id


def anchor_proof(worker, milestone_id, proof_text):
    """Anchor sha256(proof) on-chain via manage-data; returns (tx_hash, digest)."""
    from stellar_sdk import ManageData
    digest = hashlib.sha256(proof_text.encode()).hexdigest()
    op = ManageData(data_name=f"kwitansi:{milestone_id}"[:64], data_value=digest[:64].encode())
    resp = submit(worker, [op], memo=f"kwitansi:proof:{milestone_id}")
    return resp["hash"], digest


def claim(kp, cb_id):
    from stellar_sdk import ClaimClaimableBalance
    return submit(kp, [ClaimClaimableBalance(balance_id=cb_id)], memo="kwitansi:claim")["hash"]


def balance(pub):
    acct = horizon_get(f"/accounts/{pub}")
    return float([b for b in acct["balances"] if b["asset_type"] == "native"][0]["balance"])


if __name__ == "__main__":
    employer, worker = load_or_create_keys()
    print("employer", employer.public_key)
    print("worker  ", worker.public_key)
    fund(employer.public_key); fund(worker.public_key)
    print("funded via Friendbot; worker balance", balance(worker.public_key))
