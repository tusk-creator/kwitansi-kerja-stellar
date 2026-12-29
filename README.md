# Kwitansi Kerja Stellar — milestone escrow with no smart contract

**The wild mechanism:** Stellar's native **claimable balances** are the escrow.
No Soroban, no Rust, no custom contract to audit — the ledger itself enforces
who can take the money, and when.

Indonesian gig/contract workers get paid per milestone, but today they must
either trust the employer to pay after delivery, or hand over proof of income
(payslips) to prove they earn. Kwitansi Kerja fixes both sides:

1. **Lock** — employer locks milestone funds in a claimable balance.
   - Worker claimant predicate: claimable only **after** a proof-review window
     and **before** the milestone deadline (`AND(NOT before_relative, before_absolute)`).
   - Employer claimant predicate: reclaimable only **after** the deadline.
2. **Prove** — worker anchors `sha256(work proof)` on-chain (manage-data + memo)
   before claiming. The proof content stays private; the hash is public proof
   it existed at that time.
3. **Claim** — after the review window the worker claims; the ledger rejects
   early claims and late claims automatically (verified live, see below).
4. **Receipt** — every paid milestone leaves a public, timestamped on-chain
   work receipt: an income-history signal the worker can show for credit/rent
   without revealing exact salary.

## Live testnet evidence (real transactions, 29 Dec 2026)

See `evidence.json` — lock tx, claimable balance ID, proof-anchor tx, claim tx,
expiry/reclaim tx, all with stellar.expert testnet explorer links.
Benchmark `evaluate.py` runs 7 scenarios against the real testnet ledger:
early claim rejected, proof hash matches, tamper detected, claim after review
window succeeds (balance +25 XLM), late claim rejected, employer reclaim succeeds.

## Run it (judge, <30 seconds to start)

```bash
python3 -m venv .venv && .venv/bin/pip install stellar-sdk
.venv/bin/python evaluate.py   # funds testnet accounts via Friendbot, runs all scenarios
```

Testnet only; Friendbot XLM is free play money. Secret keys are generated
locally into `.env` (mode 600, gitignored) and never committed.

## Honest status

- Working end-to-end on Stellar **testnet**; not mainnet, no real users yet,
  no traction claimed. The anchored proof in the demo is a labelled fixture.
- Amounts are native XLM in the demo; the same claimable-balance predicates
  work for issued assets (e.g. USDC) with a trustline.
- Dispute resolution beyond the review window/deadline predicates is future
  work (a human arbiter claimant could be added as a third predicate).

## AI disclosure

Built with AI coding assistance, with real execution verified on testnet above.
