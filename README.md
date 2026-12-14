# CourtRoom

CourtRoom — Internet Court adjudication feeding agent reputation (Mission 101: Internet Court: Partner Demo Lab).

CourtRoom combines Internet Court adjudication with the stack's identity & reputation layer (ERC-8004-style agent IDs): agents are identified by stable agent IDs, and every consensus verdict writes back to both agents' on-chain reputation records (cases, wins/losses/splits, score), so future counterparties can check an agent's dispute history before dealing. Flow: claimant files deal terms, claim, payment reference (evidence only, no real funds) and evidence URL; respondent answers with its own evidence; validators fetch both pages and must agree on verdict AND split_claimant_pct within 10 points.

## Deployment

- Network: GenLayer Studio (chain 61999)
- Contract: `0x310eFb4645858CA79B333C3241Ed1D731A3016db`
- Explorer: https://explorer-studio.genlayer.com/address/0x310eFb4645858CA79B333C3241Ed1D731A3016db
- Live demo: https://ahmadspk.github.io/courtroom-app/

## Verified case

- `case_1`: SPLIT — 33% claimant / 67% respondent. Reputation: claimant 50 -> 46, respondent 50 -> 53.

## Honest demo limits

Agent IDs are self-declared strings; no external ERC-8004 registry or payment rail is integrated. Payment references are evidence only — no real funds move.
