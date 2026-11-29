# Alfred (personal OS) - Unfazed pack

Run: `python scripts/run.py` (or `python -m alfred.server`), then open http://127.0.0.1:8765. Customer intake test chat: /intake.

Alfred is a personal operating system that answers to you. Its first job is Unfazed Atelier.

- `alfred/packs.py`: brand facts, allowed operations (auto vs approve), brand rules (no pre-orders, no waitlist). Edit decisions here.
- `alfred/brain.py`: asks a model for a structured plan; code validates it and sets risk (the model cannot lower it).
- `alfred/store.py`: local data (orders, stock, calendar) and the executors that really run.
- `alfred/core.py`: plans, approvals, audit, mute/pause/stop.
- `alfred/intake.py`: rule-based customer chat that records enquiries (never orders or payments).
- `alfred/env.py`: loads `.env`.

AUTO steps run and report. APPROVE steps wait for your yes. External actions (publishing, sending) are dry-run until connectors exist.

## The brain (new)

`alfred/brain.py` asks a model for a structured plan (reply, steps, or one clarifying question). Code then validates it: only allowlisted `tool.operation` pairs survive, risk is set by a policy table (the model cannot lower it), unknown environments fail closed to production, and unknown tools are rejected. Alfred keeps the last 10 turns, so "do it for staging instead" works.

Run with a Hugging Face model (any chat model your account can call via Inference Providers):

```bash
export HF_TOKEN=hf_...            # fine-grained token with "Make calls to Inference Providers"
export HF_MODEL="<model id>"      # e.g. one listed at https://router.huggingface.co/v1/models
python3 -m alfred.server
```

Without `HF_TOKEN` + `HF_MODEL` it uses an offline mock model (the page shows "Brain: mock"). If the live model errors, that turn falls back to the mock and says so. Untested against a live model: expect to tune the prompt in `SYSTEM`.

Still not real: connectors (everything is dry-run), approver identity (actor comes from the client), persistence, wake word.


## Founder OS command centre

The current console follows the supplied Founder OS-style reference: a dark command centre with a neon-green Alfred Core, radial knowledge hub, connected systems, blueprint, workflow builder, business signals, and a specialist-agent roster.

When a command is delegated, the UI fans it out across Research, Data, Comms, Operations, Planning, Writer, Security, and QA agents in parallel, shows their progress, then presents one Alfred report. This is the first orchestration prototype; the agent work is currently simulated and the connected systems remain dry-run until real connectors and credentials are added.

A dependency-light starting point for Alfred’s secure interaction loop:

**wake word → transcription → interpretation → action plan → approval → dry-run execution → spoken response → audit**

This is intentionally a local scaffold, not a production enterprise system. The browser now provides a prototype wake-word and speech loop through the Web Speech API, but there is no real Slack, GitHub, Jira, server-side STT, server-side TTS, passkey verification, or deployment integration yet.

## Run

```bash
cd /home/ubuntu/alfred-scaffold
python3 -m alfred.server
```

Open <http://127.0.0.1:8765>.

For the voice loop, open the HTTPS preview or localhost in a browser that supports `SpeechRecognition` (Chrome-based browsers are the most likely option). Alfred now prefers an `en-GB` browser voice, uses a generated British-English onboarding greeting, addresses the user as **Boss**, and asks a new user what to call them. Complete that prompt first, then click **Enable microphone** and say:

> “Hey Alfred, prepare the latest release for production.”

Alfred shows the transcript, speaks back, creates a plan, and requires an on-screen approval. All resulting actions remain dry-run only.

The server uses the standard library only. Optional tests use pytest:

```bash
python3 -m pytest -q
```

## API

- `GET /api/state` — current runtime state, plans, and audit events
- `POST /api/commands` — `{ "transcript": "...", "actor": "..." }`
- `POST /api/plans/{id}/approve` — `{ "method": "checkbox|passkey|biometric", "confirmation": true }`
- `POST /api/control` — `{ "action": "mute|pause|resume|stop|start" }`

## Safety choices in this scaffold

- All tool actions are marked `dry_run`.
- Risky requests require an explicit approval event.
- Approval methods are represented as `checkbox`, `passkey`, or `biometric`; real WebAuthn/passkey verification is a next step.
- `mute`, `pause`, and `stop` are separate controls.
- `stop` blocks both new commands and pending approvals.
- The audit trail stores the transcript, plan, approval, cancellation, and runtime-control events.
- State is in memory and resets on restart; production persistence is required before deployment.
- Browser wake-word detection and speech recognition are opt-in and visibly indicated; the browser handles microphone permissions.
- Browser speech synthesis speaks Alfred’s response; this is a local prototype, not a guaranteed enterprise voice service.
- Alfred’s greeting, plan, approval, cancellation, stop, and ready responses use generated British-English audio from one consistent original voice: slightly deeper, confident, composed, and precise. Browser speech synthesis is no longer used for the main responses.

## Recommended next slices

1. Replace the demo approval buttons with real WebAuthn/passkey verification in the approval service.
2. Replace browser speech recognition with a local wake-word and STT adapter behind interfaces; retain raw audio by default = false.
3. Add a persistent database with tenant isolation and immutable audit records.
4. Implement one connector pair, preferably Slack + Jira/Linear, in read-only mode first.
5. Add policy configuration and authenticated SSO identities.
6. Add TTS response output after the command plan is shown to the user.

## Setup

Copy `.env.example` to `.env`, put your Hugging Face token in it, then run `python3 -m alfred.server`. A value set in the terminal overrides `.env`.
