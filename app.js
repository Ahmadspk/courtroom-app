import { createClient, createAccount, generatePrivateKey } from "genlayer-js";
import { studionet } from "genlayer-js/chains";

const CONTRACT = "0x310eFb4645858CA79B333C3241Ed1D731A3016db";
const $ = (id) => document.getElementById(id);
const log = (m) => { $("log").textContent += m + "\n"; };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Throwaway demo accounts, generated in-browser, Studio test GEN only.
function loadAccount(role) {
  const k = "courtroom-demo-" + role;
  let pk = localStorage.getItem(k);
  if (!pk) { pk = generatePrivateKey(); localStorage.setItem(k, pk); }
  return createAccount(pk);
}
const accounts = { claimant: loadAccount("claimant"), respondent: loadAccount("respondent") };
const clients = {
  claimant: createClient({ chain: studionet, account: accounts.claimant }),
  respondent: createClient({ chain: studionet, account: accounts.respondent }),
};
const readClient = clients.claimant;

async function fund(address) {
  await fetch("https://studio.genlayer.com/api", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      jsonrpc: "2.0", id: 1, method: "sim_fundAccount",
      params: [address, 10],
    }),
  });
}

function showAccount() {
  $("account").textContent = accounts[$("role").value].address;
}
$("role").addEventListener("change", showAccount);
showAccount();

async function write(role, functionName, args) {
  const client = clients[role];
  await fund(accounts[role].address);
  const est = await client.estimateTransactionFeesForWrite({
    address: CONTRACT, functionName, args,
  }).catch(() => client.estimateTransactionFees());
  const hash = await client.writeContract({
    address: CONTRACT, functionName, args,
    fees: { distribution: est.distribution, feeValue: est.feeValue },
  });
  log(functionName + " tx " + hash + " — waiting for finalization…");
  const receipt = await client.waitForTransactionReceipt({
    hash, waitUntil: "finalized", interval: 5000, retries: 90,
  });
  log(functionName + " finalized, status " + receipt.status +
      (receipt.result_name ? " (" + receipt.result_name + ")" : ""));
  return receipt;
}

function busy(btn, fn) {
  return async () => {
    btn.disabled = true;
    try { await fn(); await refresh(); }
    catch (e) { log("Error: " + (e?.message ?? e)); }
    finally { btn.disabled = false; }
  };
}

$("file").addEventListener("click", busy($("file"), async () => {
  requireFields([
    ["Claimant agent ID", $("claimantId").value],
    ["Respondent agent ID", $("respondentId").value],
    ["Deal terms", $("terms").value, 1000],
    ["Payment reference", $("payref").value, 200],
    ["Claim", $("claim").value, 1000],
  ]);
  requireUrl("Claimant evidence URL", $("cevidence").value.trim());
  $("role").value = "claimant"; showAccount();
  await write("claimant", "file_case", [
    $("claimantId").value.trim(), $("respondentId").value.trim(),
    $("terms").value, $("payref").value, $("claim").value, $("cevidence").value.trim(),
  ]);
  const ids = await readClient.readContract({
    address: CONTRACT, functionName: "list_case_ids", args: [],
  });
  const last = ids[ids.length - 1];
  if (last) { $("caseid").value = last; log("Filed " + last); }
}));

$("respond").addEventListener("click", busy($("respond"), async () => {
  requireFields([
    ["Case ID", $("caseid").value],
    ["Response", $("response").value, 1000],
  ]);
  requireUrl("Respondent evidence URL", $("revidence").value.trim());
  $("role").value = "respondent"; showAccount();
  await write("respondent", "respond", [
    $("caseid").value.trim(), $("response").value, $("revidence").value.trim(),
  ]);
}));

$("adjudicate").addEventListener("click", busy($("adjudicate"), async () => {
  requireFields([["Case ID", $("caseid").value]]);
  await write($("role").value, "adjudicate", [$("caseid").value.trim()]);
  const kase = await readClient.readContract({
    address: CONTRACT, functionName: "get_case", args: [$("caseid").value.trim()],
  });
  log("Verdict: " + kase.verdict + " · split to claimant " +
      kase.split_claimant_pct + "% · " + kase.reasoning);
}));

function setLive(ok, detail) {
  const el = $("liveStatus");
  if (!el) return;
  const ts = new Date().toISOString();
  el.innerHTML = ok
    ? `<span class="badge CLAIMANT">LIVE</span> Authoritative contract state read ` +
      `from GenLayer Studio at <b>${esc(ts)}</b> · contract ` +
      `<span class="mono">${esc(CONTRACT)}</span> · ${esc(detail)}`
    : `<span class="badge RESPONDENT">READ FAILED</span> Could not read contract ` +
      `state at <b>${esc(ts)}</b>: ${esc(detail)} — no stale or hardcoded ` +
      `result is shown; press Refresh to retry.`;
}

function requireFields(pairs) {
  for (const [label, value, max] of pairs) {
    if (!String(value).trim()) throw new Error(label + " is required.");
    if (max && String(value).length > max)
      throw new Error(label + " must be at most " + max + " characters.");
  }
}
function requireUrl(label, value) {
  let u;
  try { u = new URL(value); } catch { throw new Error(label + " must be a valid URL."); }
  if (u.protocol !== "https:" && u.protocol !== "http:")
    throw new Error(label + " must be an http(s) URL validators can fetch.");
}

function caseCard(kase) {
  const pct = Math.max(0, Math.min(100, Number(kase.split_claimant_pct) || 0));
  const verdict = kase.verdict
    ? `<span class="badge ${esc(kase.verdict)}">${esc(kase.verdict)}</span>
       <b>${esc(pct)}% to claimant / ${esc(100 - pct)}% to respondent</b>
       <div class="splitbar"><i style="width:${pct}%"></i></div>`
    : `<span class="badge ${esc(kase.status)}">${esc(kase.status)}</span>`;
  return `<article class="card case">
    <h3>${esc(kase.id)} ${verdict}</h3>
    <p><b>${esc(kase.claimant_agent_id)}</b> v <b>${esc(kase.respondent_agent_id)}</b></p>
    <p><b>Deal terms:</b> ${esc(kase.deal_terms)}</p>
    ${kase.payment_ref ? `<p><b>Payment reference (evidence only):</b> ${esc(kase.payment_ref)}</p>` : ""}
    <p><b>Claim:</b> ${esc(kase.claim)}<br>
      <span class="muted">Evidence: <a href="${esc(kase.claimant_evidence_url)}">${esc(kase.claimant_evidence_url)}</a></span></p>
    ${kase.response ? `<p><b>Response:</b> ${esc(kase.response)}<br>
      <span class="muted">Evidence: <a href="${esc(kase.respondent_evidence_url)}">${esc(kase.respondent_evidence_url)}</a></span></p>` : ""}
    ${kase.reasoning ? `<p><b>Validator reasoning:</b> ${esc(kase.reasoning)}</p>` : ""}
    <p class="muted">claimant <span class="mono">${esc(kase.claimant_address)}</span>
      ${kase.respondent_address ? `· respondent <span class="mono">${esc(kase.respondent_address)}</span>` : ""}</p>
    ${kase.status === "OPEN"
      ? `<button class="ghost" data-act="respond" data-case="${esc(kase.id)}">Respond to ${esc(kase.id)}</button>`
      : ""}
    ${kase.status === "RESPONDED"
      ? `<button data-act="adjudicate" data-case="${esc(kase.id)}">Adjudicate ${esc(kase.id)}</button>`
      : ""}
  </article>`;
}

async function refresh() {
  const [stats, caseIds, agentIds] = await Promise.all([
    readClient.readContract({ address: CONTRACT, functionName: "get_stats", args: [] }),
    readClient.readContract({ address: CONTRACT, functionName: "list_case_ids", args: [] }),
    readClient.readContract({ address: CONTRACT, functionName: "list_agent_ids", args: [] }),
  ]);
  $("stats").innerHTML =
    `<div><b>${esc(stats.total_cases)}</b><span>cases filed</span></div>
     <div><b>${esc(stats.decided_cases)}</b><span>decided</span></div>
     <div><b>${esc(stats.claimant_wins)}</b><span>claimant wins</span></div>
     <div><b>${esc(stats.respondent_wins)}</b><span>respondent wins</span></div>
     <div><b>${esc(stats.splits)}</b><span>splits</span></div>`;
  $("policy").textContent =
    `Consensus rule: validators must agree on the verdict exactly and on ` +
    `split_claimant_pct within ${stats.split_tolerance} points — agreement covers ` +
    `the money decision, not just the label. Each verdict also updates both ` +
    `agents' on-chain reputation records below.`;
  const agents = [];
  for (const id of agentIds) {
    agents.push(await readClient.readContract({
      address: CONTRACT, functionName: "get_agent", args: [id],
    }));
  }
  $("agents").innerHTML = agents.length
    ? agents.map((a) =>
        `<div><b>${esc(a.agent_id)}</b> — reputation <b>${esc(a.reputation)}/100</b> · ` +
        `${esc(a.cases)} cases · ${esc(a.wins)}W / ${esc(a.losses)}L / ${esc(a.splits)} split</div>`
      ).join("")
    : `<p class="muted">No agents yet.</p>`;
  const cases = [];
  for (const id of caseIds) {
    cases.push(await readClient.readContract({
      address: CONTRACT, functionName: "get_case", args: [id],
    }));
  }
  $("cases").innerHTML = cases.length
    ? cases.slice().reverse().map(caseCard).join("")
    : `<p class="muted">No cases yet — file the first one above.</p>`;
  setLive(true,
    `${stats.total_cases} case(s), ${agentIds.length} agent record(s) ` +
    `read via get_stats/list_case_ids/get_case/list_agent_ids/get_agent.`);
}

$("refresh").addEventListener("click", () =>
  refresh().catch((e) => {
    setLive(false, e?.message ?? e);
    log("Error: " + (e?.message ?? e));
  }));

// Per-case action buttons fill the form above and jump to it.
$("cases").addEventListener("click", (ev) => {
  const btn = ev.target.closest("button[data-act]");
  if (!btn) return;
  $("caseid").value = btn.dataset.case;
  if (btn.dataset.act === "respond") {
    $("role").value = "respondent"; showAccount();
    $("response").scrollIntoView({ behavior: "smooth", block: "center" });
    $("response").focus();
  } else {
    $("adjudicate").scrollIntoView({ behavior: "smooth", block: "center" });
    $("adjudicate").focus();
  }
});

refresh().catch((e) => {
  setLive(false, e?.message ?? e);
  $("stats").innerHTML = "<span>Could not read chain state: " + esc(e?.message ?? e) + "</span>";
  $("agents").innerHTML = "";
  $("cases").innerHTML = "";
});
// Keep the displayed state fresh without a manual reload.
setInterval(() => refresh().catch((e) => setLive(false, e?.message ?? e)), 60000);
