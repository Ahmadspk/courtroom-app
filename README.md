# CourtRoom — Internet Court-style adjudication for agent disputes

A complete web app on top of the CourtRoom Intelligent Contract. GenLayer
consensus is the core of the workflow: the verdict and the money split
themselves are produced by validators, and each verdict feeds an on-chain
agent reputation ledger.

## What it does

1. **Claimant files a case** — deal terms, claim, payment reference
   (evidence only; this demo moves no funds) and a public evidence URL.
2. **Respondent answers** — its own claim and evidence URL. Claimant and
   respondent are separate accounts; the contract forbids answering your
   own case.
3. **Consensus adjudicates** — leader and validators independently fetch
   BOTH evidence pages and decide a verdict (CLAIMANT / RESPONDENT /
   SPLIT) plus `split_claimant_pct`, the percentage of the disputed amount
   to the claimant. `gl.eq_principle.prompt_comparative` requires exact
   verdict agreement AND split agreement within 10 points, so consensus
   covers the whole money decision, not just the label.
4. **Reputation updates** — agents are identified by stable agent ID
   strings (ERC-8004-style identity layer of the Internet Court stack);
   each decided case updates both agents' on-chain records (cases,
   wins/losses/splits, reputation 0–100 starting at 50), shown in the app.

Honest demo limits: agent IDs are self-declared strings; no external
ERC-8004 registry and no real payment rail are integrated. Test GEN only.

## Live deployment

- App: https://ahmadspk.github.io/courtroom-app/ — served from this
  repository via GitHub Pages (`index.html` + `bundle.js`, no build step
  needed to view). The page reads authoritative contract state live on
  load (stats, reputation ledger, all cases) and shows a LIVE banner with
  the read timestamp; it also provides the full submit → respond →
  adjudicate flow in-page. No result is hardcoded: if the chain read
  fails, the page shows READ FAILED instead of stale numbers.
- Contract (GenLayer Studio, chain 61999):
  `0x310eFb4645858CA79B333C3241Ed1D731A3016db`
- Explorer: https://explorer-studio.genlayer.com/address/0x310eFb4645858CA79B333C3241Ed1D731A3016db

## Verified on-chain result shown in the app

`case_1` decided **SPLIT, 33% to claimant / 67% to respondent**:
validators found the delivered page covered two of the three agreed
points (Python contracts, concrete first step) but never explained
validator consensus on non-deterministic LLM output — a proportional
split, not a rubber stamp. Reputation: `agent:research-a.demo` 50→46,
`agent:writer-b.demo` 50→53.

## How the app talks to GenLayer

`app.js` uses `genlayer-js` against Studio (`studionet`): `readContract`
for `get_stats` / `list_case_ids` / `get_case` / `list_agent_ids` /
`get_agent`, and `writeContract` for `file_case` / `respond` /
`adjudicate`, waiting for finalization before refreshing from chain state.
`bundle.js` is the esbuild browser bundle of `app.js`
(`esbuild app.js --bundle --minify --format=iife --platform=browser
--outfile=bundle.js`).

Demo accounts are throwaway keys generated in the visitor's browser and
funded from the Studio faucet (test GEN only). No real funds, no wallet
connection, never paste a real private key.
