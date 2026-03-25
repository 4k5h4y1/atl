# ATL User Guide — AI Tech Lead for VPN Diagnostics

**Version:** 0.1.0 | **Audience:** Check Point TAC Engineers

---

## What is ATL?

ATL (AI Tech Lead) is a diagnostic copilot that helps you troubleshoot Check Point site-to-site VPN issues faster. It analyzes command output and log files, ranks failure hypotheses by evidence strength, and recommends the most discriminating next diagnostic command.

ATL works in two modes:
1. **Replay Mode** — Upload a transcript of commands you've already run; ATL processes it turn-by-turn
2. **Chat Mode** — Describe the issue or paste individual outputs; ATL adapts interactively

ATL is **evidence-first**: every hypothesis comes with the exact signals that support or contradict it.

---

## Quick Start

### Option A: Replay Mode (Transcript Upload)

1. Open ATL in your browser (http://localhost:3000 in dev)
2. Click **New Session**
3. Paste your transcript — a sequence of `[gateway]# command` / output pairs
4. Click **Create Session**
5. Use the **Step** button to process each turn, or **Analyze** to run all at once
6. The Analysis Panel shows:
   - Ranked hypotheses with confidence bands (High / Medium / Low)
   - Supporting and contradicting evidence for each
   - Recommended next diagnostic step

### Option B: Chat Mode

1. Open ATL and click **New Session**
2. Switch to **Chat / Analyze** mode
3. Describe the issue in plain English:
   > "VPN tunnel to 10.1.1.1 is down. It stopped working after we changed the phase 1 proposal last night. The peer is a Cisco ASA."
4. ATL will ask clarifying questions and progressively build its hypothesis
5. Paste additional command output when available — ATL will extract signals and update its analysis

---

## Understanding the Analysis Output

### Hypothesis List

Each hypothesis has:
- **Rank**: 1 = most likely given current evidence
- **Confidence**: High / Medium / Low
- **Supporting Evidence**: signals that increase this hypothesis's score
- **Contradicting Evidence**: signals that decrease this hypothesis's score
- **Missing Evidence**: what additional data would confirm or rule out this hypothesis

### Signal Names

Signals follow the format `namespace.signal_name`. Common ones:

| Signal | What it means |
|--------|---------------|
| `debug.no_proposal_chosen` | NO_PROPOSAL_CHOSEN notification seen in IKE debug |
| `ike.phase1_sa_present` | IKE SA table shows at least one active SA |
| `ipsec.phase2_sa_present` | SADB shows active Phase 2 SAs |
| `ipsec.pfs_mismatch_detected` | PFS mismatch detected in vpn debug output |
| `debug.auth_failed` | AUTHENTICATION_FAILED in IKE log |
| `tunnel.active_count` | Number of active VPN tunnels |

### Recommended Next Step

The **Next Step** card shows:
- **Command family**: the category of command to run (e.g., `collect_ike_debug`)
- **Why now**: what this command will reveal that the current evidence cannot
- **Safety class**: Always `safe_read_only` — ATL never suggests config changes

---

## Supported Input Types

ATL classifies every input automatically:

| Type | Example | What ATL extracts |
|------|---------|-------------------|
| `transcript` | Multi-command session output | Signals from each command in sequence |
| `log_file` | iked.elg or vpnd.elg content | Failure codes, peer IPs, error patterns |
| `single_command_output` | One command's output | Signals specific to that command family |
| `natural_language` | Plain-text description | Triage fields (issue_mode, peer_ip, IKE version) |
| `mixed` | Combination | Both signals and triage updates |

---

## Supported IKE Versions and Issue Classes

### IKEv1

| Issue Class | What it diagnoses |
|-------------|-------------------|
| `ikev1_phase1_proposal_mismatch` | Phase 1 crypto proposal rejected (NO_PROPOSAL_CHOSEN) |
| `ikev1_phase1_psk_mismatch` | Pre-shared key mismatch (AUTHENTICATION_FAILED) |
| `ikev1_phase1_cert_auth_failure` | Certificate authentication failure |
| `ikev1_phase1_key_exchange_failure` | DH key exchange failure |
| `ikev1_phase2_pfs_mismatch` | Phase 2 PFS group mismatch |
| `ikev1_phase2_proposal_mismatch` | Phase 2 crypto proposal mismatch |
| `ikev1_phase2_enc_domain_mismatch` | Encryption domain / proxy ID mismatch |

### IKEv2

| Issue Class | What it diagnoses |
|-------------|-------------------|
| `ikev2_init_proposal_mismatch` | IKE_SA_INIT proposal rejected |
| `ikev2_auth_failure` | IKE_AUTH authentication failure |
| `ikev2_enc_domain_mismatch` | Traffic selector / encryption domain mismatch |

### Traffic Issues (tunnel up, traffic fails)

| Issue Class | What it diagnoses |
|-------------|-------------------|
| `traffic_not_matching_vpn` | Traffic not matching VPN encryption domain |
| `traffic_enc_domain_overlap` | Duplicate or overlapping encryption domains |
| `traffic_implicit_rule_mismatch` | Implicit drop rule blocking VPN traffic |
| `traffic_rulebase_block` | Security policy blocking VPN traffic |
| `traffic_wrong_tunnel` | Traffic routing through wrong tunnel |
| `traffic_drop_in_kernel` | Kernel drop (zdebug) on VPN traffic |

---

## Tips for Better Results

1. **Include both Phase 1 and Phase 2 state commands** — IKE_SA_table + SADB together tell ATL whether the issue is in Phase 1 or Phase 2.

2. **Paste vpn debug trunc output when available** — This is the highest-signal input ATL can receive for proposal mismatch diagnosis.

3. **Answer the clarifying questions** — Knowing `was_working_before`, `ike_version`, and `peer_ip` upfront allows ATL to filter hypotheses more aggressively.

4. **Use the Step button** — Stepping through turns one at a time lets you see how ATL's hypothesis ranking updates as new evidence arrives.

5. **Check the Missing Evidence section** — If ATL shows missing evidence, that is the next command you should run.

---

## Keyboard Shortcuts (Frontend)

| Key | Action |
|-----|--------|
| `S` (in Replay mode) | Step to next turn |
| `A` | Run full analyze |
| `C` | Switch to Chat mode |
| `R` | Switch to Replay mode |

---

## Privacy and Data Handling

- All session data is stored locally in your ATL instance (no external services in degraded mode)
- When LLM synthesis is enabled, the reasoning trace is sent to Anthropic's API — do not paste sensitive credentials in transcript input
- IKE debug logs may contain information about cryptographic capabilities — handle per your organization's data policy
