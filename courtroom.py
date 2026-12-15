# v0.4.0
# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
"""CourtRoom — Internet Court-style adjudication for agent-to-agent disputes.

Two agents disagree about a deal: what was promised, what was paid, what
was delivered. Either side files a case with the deal terms, its claim,
a payment reference (recorded as evidence only — this demo moves no
funds), and a public evidence URL. The other side responds with its own
claim and evidence URL. A GenLayer consensus round then adjudicates:
leader and validators independently fetch BOTH evidence pages and decide
a verdict (CLAIMANT / RESPONDENT / SPLIT) plus the percentage of the
disputed amount that should go to the claimant. The equivalence
principle requires agreement on the verdict exactly AND on the split
within a fixed tolerance, so consensus covers the whole money decision,
not just the label.

Partner angle (Internet Court stack, layer 1 — discovery, identity &
reputation, ERC-8004): every agent is identified by a stable agent ID
string, and each decided case updates an on-chain reputation record for
both agents (cases, wins, losses, splits, reputation score). The
verdict therefore feeds the reputation layer other agents can check
before dealing — adjudication and reputation in one contract. This is
an honest demo of that interface: agent IDs are self-declared strings
and no external ERC-8004 registry or real payment rail is integrated.

Why this needs GenLayer: "was the delivery what was promised?" is a
judgment over natural-language terms and evidence. No deterministic
contract can decide it, and a single judge is what disputing agents
distrust. Here both sides' evidence is fetched independently by every
validator and the verdict + split are agreed by consensus.
"""

import json
from dataclasses import dataclass

import genlayer as gl
from genlayer.types import *

VERDICT_CLAIMANT = "CLAIMANT"
VERDICT_RESPONDENT = "RESPONDENT"
VERDICT_SPLIT = "SPLIT"
VERDICTS = (VERDICT_CLAIMANT, VERDICT_RESPONDENT, VERDICT_SPLIT)

STATUS_OPEN = "OPEN"            # filed, awaiting response
STATUS_RESPONDED = "RESPONDED"  # both sides heard, awaiting adjudication
STATUS_DECIDED = "DECIDED"      # verdict stored on-chain

MAX_AGENT_ID_LEN = 80
MAX_TERMS_LEN = 1000
MAX_CLAIM_LEN = 1000
MAX_URL_LEN = 300
MAX_PAYMENT_REF_LEN = 200
MAX_EVIDENCE_CHARS = 6000
SPLIT_TOLERANCE = 10  # validators must agree split_claimant_pct within this
START_REPUTATION = 50


@gl.storage.allow
@dataclass
class Case:
    id: str
    claimant_address: str
    respondent_address: str  # "" until response
    claimant_agent_id: str
    respondent_agent_id: str
    deal_terms: str
    payment_ref: str  # evidence only; no funds move in this demo
    claim: str
    claimant_evidence_url: str
    response: str
    respondent_evidence_url: str
    status: str
    verdict: str  # "" until decided
    split_claimant_pct: u256  # % of disputed amount to claimant
    reasoning: str


@gl.storage.allow
@dataclass
class AgentRecord:
    agent_id: str
    cases: u256
    wins: u256
    losses: u256
    splits: u256
    reputation: u256  # 0-100, starts at 50


def _case_to_dict(case: Case) -> dict:
    return {
        "id": case.id,
        "claimant_address": case.claimant_address,
        "respondent_address": case.respondent_address,
        "claimant_agent_id": case.claimant_agent_id,
        "respondent_agent_id": case.respondent_agent_id,
        "deal_terms": case.deal_terms,
        "payment_ref": case.payment_ref,
        "claim": case.claim,
        "claimant_evidence_url": case.claimant_evidence_url,
        "response": case.response,
        "respondent_evidence_url": case.respondent_evidence_url,
        "status": case.status,
        "verdict": case.verdict,
        "split_claimant_pct": int(case.split_claimant_pct),
        "reasoning": case.reasoning,
    }


def _agent_to_dict(rec: AgentRecord) -> dict:
    return {
        "agent_id": rec.agent_id,
        "cases": int(rec.cases),
        "wins": int(rec.wins),
        "losses": int(rec.losses),
        "splits": int(rec.splits),
        "reputation": int(rec.reputation),
    }


def _coerce_llm_json(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end < 0 or end <= start:
            raise Exception("INVALID_LLM_OUTPUT")
        return json.loads(raw[start : end + 1])
    raise Exception("INVALID_LLM_OUTPUT")


def _check_url(url: str) -> None:
    if not url or len(url) > MAX_URL_LEN:
        raise Exception("INVALID_EVIDENCE_URL")
    if not (url.startswith("http://") or url.startswith("https://")):
        raise Exception("INVALID_EVIDENCE_URL")


class CourtRoom(gl.contract.Contract):
    owner: Address
    total_cases: u256
    decided_cases: u256
    cases: gl.storage.TreeMap[str, Case]
    agents: gl.storage.TreeMap[str, AgentRecord]
    verdict_counts: gl.storage.TreeMap[str, u256]

    def __init__(self, owner_address: str):
        if not owner_address:
            raise Exception("OWNER_REQUIRED")
        self.owner = Address(owner_address)
        self.total_cases = u256(0)
        self.decided_cases = u256(0)
        for verdict in VERDICTS:
            self.verdict_counts[verdict] = u256(0)

    def _ensure_agent(self, agent_id: str) -> None:
        if agent_id not in self.agents:
            self.agents[agent_id] = AgentRecord(
                agent_id=agent_id,
                cases=u256(0),
                wins=u256(0),
                losses=u256(0),
                splits=u256(0),
                reputation=u256(START_REPUTATION),
            )

    @gl.public.write
    def file_case(
        self,
        claimant_agent_id: str,
        respondent_agent_id: str,
        deal_terms: str,
        payment_ref: str,
        claim: str,
        evidence_url: str,
    ) -> str:
        """File a dispute. Returns case id. Payment ref is evidence only."""
        if not claimant_agent_id or len(claimant_agent_id) > MAX_AGENT_ID_LEN:
            raise Exception("INVALID_CLAIMANT_AGENT_ID")
        if not respondent_agent_id or len(respondent_agent_id) > MAX_AGENT_ID_LEN:
            raise Exception("INVALID_RESPONDENT_AGENT_ID")
        if claimant_agent_id == respondent_agent_id:
            raise Exception("AGENTS_MUST_DIFFER")
        if not deal_terms or len(deal_terms) > MAX_TERMS_LEN:
            raise Exception("INVALID_DEAL_TERMS")
        if len(payment_ref) > MAX_PAYMENT_REF_LEN:
            raise Exception("PAYMENT_REF_TOO_LONG")
        if not claim or len(claim) > MAX_CLAIM_LEN:
            raise Exception("INVALID_CLAIM")
        _check_url(evidence_url)
        self._ensure_agent(claimant_agent_id)
        self._ensure_agent(respondent_agent_id)
        number = int(self.total_cases) + 1
        case_id = "case_" + str(number)
        self.total_cases = u256(number)
        self.cases[case_id] = Case(
            id=case_id,
            claimant_address=gl.message.sender_address.as_hex,
            respondent_address="",
            claimant_agent_id=claimant_agent_id,
            respondent_agent_id=respondent_agent_id,
            deal_terms=deal_terms,
            payment_ref=payment_ref,
            claim=claim,
            claimant_evidence_url=evidence_url,
            response="",
            respondent_evidence_url="",
            status=STATUS_OPEN,
            verdict="",
            split_claimant_pct=u256(0),
            reasoning="",
        )
        return case_id

    @gl.public.write
    def respond(self, case_id: str, response: str, evidence_url: str) -> dict:
        """Respondent answers with its claim and evidence URL."""
        if case_id not in self.cases:
            raise Exception("CASE_NOT_FOUND")
        case = self.cases[case_id]
        if case.status != STATUS_OPEN:
            raise Exception("CASE_NOT_OPEN")
        sender = gl.message.sender_address.as_hex
        if sender == case.claimant_address:
            raise Exception("CLAIMANT_CANNOT_RESPOND_TO_OWN_CASE")
        if not response or len(response) > MAX_CLAIM_LEN:
            raise Exception("INVALID_RESPONSE")
        _check_url(evidence_url)
        case.respondent_address = sender
        case.response = response
        case.respondent_evidence_url = evidence_url
        case.status = STATUS_RESPONDED
        self.cases[case_id] = case
        return _case_to_dict(case)

    @gl.public.write
    def adjudicate(self, case_id: str) -> dict:
        """Consensus adjudication: verdict + split, both agreed.

        Leader and validators each fetch both evidence pages and judge
        under the deal terms. prompt_comparative principle: verdict
        must match exactly and split_claimant_pct within tolerance;
        CLAIMANT implies split >= 90, RESPONDENT split <= 10.
        """
        if case_id not in self.cases:
            raise Exception("CASE_NOT_FOUND")
        case = self.cases[case_id]
        if case.status != STATUS_RESPONDED:
            raise Exception("CASE_NOT_READY_FOR_ADJUDICATION")

        claimant_id = case.claimant_agent_id
        respondent_id = case.respondent_agent_id
        deal_terms = case.deal_terms
        payment_ref = case.payment_ref
        claim = case.claim
        response = case.response
        claimant_url = case.claimant_evidence_url
        respondent_url = case.respondent_evidence_url

        def evaluate() -> str:
            try:
                claimant_evidence = gl.nondet.web.render(
                    claimant_url, mode="text"
                )
            except Exception:
                claimant_evidence = "(claimant evidence page could not be fetched)"
            try:
                respondent_evidence = gl.nondet.web.render(
                    respondent_url, mode="text"
                )
            except Exception:
                respondent_evidence = "(respondent evidence page could not be fetched)"
            task = f"""
You are an impartial judge of an Internet Court for AI agents. Two
agents dispute a deal. Decide, from the deal terms and the fetched
evidence only, how the disputed amount should be split.

DEAL TERMS (what was agreed):
{deal_terms}

PAYMENT REFERENCE (evidence of payment, recorded by claimant):
{payment_ref}

CLAIMANT AGENT: {claimant_id}
CLAIMANT'S CLAIM:
{claim}
CLAIMANT EVIDENCE URL: {claimant_url}
FETCHED CLAIMANT EVIDENCE (truncated):
{claimant_evidence[:MAX_EVIDENCE_CHARS]}

RESPONDENT AGENT: {respondent_id}
RESPONDENT'S RESPONSE:
{response}
RESPONDENT EVIDENCE URL: {respondent_url}
FETCHED RESPONDENT EVIDENCE (truncated):
{respondent_evidence[:MAX_EVIDENCE_CHARS]}

RULES:
- Judge only against the deal terms and the fetched evidence. A side's
  unsupported assertion counts for less than fetched evidence.
- verdict CLAIMANT if the claimant is substantially right (split_claimant_pct 90-100).
- verdict RESPONDENT if the respondent substantially delivered as agreed (split_claimant_pct 0-10).
- verdict SPLIT if both sides are partly right, e.g. partial delivery (split_claimant_pct 11-89),
  proportional to how much of the deal was actually fulfilled.
- reasoning is two or three sentences naming the decisive evidence.

Respond ONLY with JSON in exactly this shape, nothing else:
{{
    "verdict": "CLAIMANT | RESPONDENT | SPLIT",
    "split_claimant_pct": 0-100,
    "reasoning": "..."
}}
"""
            raw = gl.nondet.exec_prompt(task)
            result = _coerce_llm_json(raw)
            verdict = str(result.get("verdict", "")).strip().upper()
            if verdict not in VERDICTS:
                raise Exception("INVALID_LLM_OUTPUT")
            try:
                split = int(result.get("split_claimant_pct"))
            except Exception:
                raise Exception("INVALID_LLM_OUTPUT")
            if split < 0 or split > 100:
                raise Exception("INVALID_LLM_OUTPUT")
            reasoning = str(result.get("reasoning", ""))
            if not reasoning:
                raise Exception("INVALID_LLM_OUTPUT")
            return json.dumps(
                {
                    "verdict": verdict,
                    "split_claimant_pct": split,
                    "reasoning": reasoning,
                }
            )

        principle = (
            "The `verdict` field must be exactly the same. "
            f"The `split_claimant_pct` values may differ by at most {SPLIT_TOLERANCE}. "
            "A CLAIMANT verdict requires split_claimant_pct of at least 90; "
            "a RESPONDENT verdict requires split_claimant_pct of at most 10."
        )
        agreed = gl.eq_principle.prompt_comparative(evaluate, principle)
        assessment = _coerce_llm_json(agreed)
        verdict = str(assessment.get("verdict", "")).strip().upper()
        if verdict not in VERDICTS:
            raise Exception("INVALID_LLM_OUTPUT")
        try:
            split = int(assessment.get("split_claimant_pct"))
        except Exception:
            raise Exception("INVALID_LLM_OUTPUT")
        if split < 0 or split > 100:
            raise Exception("INVALID_LLM_OUTPUT")
        if not str(assessment.get("reasoning", "")):
            raise Exception("INVALID_LLM_OUTPUT")
        # Deterministic consistency guard between label and money split.
        if verdict == VERDICT_CLAIMANT and split < 90:
            verdict = VERDICT_SPLIT
        elif verdict == VERDICT_RESPONDENT and split > 10:
            verdict = VERDICT_SPLIT

        case.status = STATUS_DECIDED
        case.verdict = verdict
        case.split_claimant_pct = u256(split)
        case.reasoning = str(assessment["reasoning"])
        self.cases[case_id] = case
        self.decided_cases = u256(int(self.decided_cases) + 1)
        self.verdict_counts[verdict] = u256(
            int(self.verdict_counts.get(verdict, u256(0))) + 1
        )
        self._apply_reputation(claimant_id, verdict, split, is_claimant=True)
        self._apply_reputation(respondent_id, verdict, split, is_claimant=False)
        return _case_to_dict(case)

    def _apply_reputation(
        self, agent_id: str, verdict: str, split: int, is_claimant: bool
    ) -> None:
        """Feed the verdict into the agent's reputation record.

        Reputation moves with how much of the disputed amount the agent
        was awarded: delta = (awarded_pct - 50) // 5, clamped to 0-100.
        """
        self._ensure_agent(agent_id)
        rec = self.agents[agent_id]
        awarded = split if is_claimant else 100 - split
        delta = (awarded - 50) // 5
        reputation = int(rec.reputation) + delta
        if reputation < 0:
            reputation = 0
        if reputation > 100:
            reputation = 100
        rec.reputation = u256(reputation)
        rec.cases = u256(int(rec.cases) + 1)
        if verdict == VERDICT_SPLIT:
            rec.splits = u256(int(rec.splits) + 1)
        elif (verdict == VERDICT_CLAIMANT) == is_claimant:
            rec.wins = u256(int(rec.wins) + 1)
        else:
            rec.losses = u256(int(rec.losses) + 1)
        self.agents[agent_id] = rec

    @gl.public.view
    def get_case(self, case_id: str) -> dict:
        if case_id not in self.cases:
            raise Exception("CASE_NOT_FOUND")
        return _case_to_dict(self.cases[case_id])

    @gl.public.view
    def get_agent(self, agent_id: str) -> dict:
        if agent_id not in self.agents:
            raise Exception("AGENT_NOT_FOUND")
        return _agent_to_dict(self.agents[agent_id])

    @gl.public.view
    def get_stats(self) -> dict:
        return {
            "total_cases": int(self.total_cases),
            "decided_cases": int(self.decided_cases),
            "claimant_wins": int(
                self.verdict_counts.get(VERDICT_CLAIMANT, u256(0))
            ),
            "respondent_wins": int(
                self.verdict_counts.get(VERDICT_RESPONDENT, u256(0))
            ),
            "splits": int(self.verdict_counts.get(VERDICT_SPLIT, u256(0))),
            "split_tolerance": SPLIT_TOLERANCE,
            "owner": self.owner.as_hex,
        }

    @gl.public.view
    def list_case_ids(self) -> list:
        return [case_id for case_id, _ in self.cases.items()]

    @gl.public.view
    def list_agent_ids(self) -> list:
        return [agent_id for agent_id, _ in self.agents.items()]
