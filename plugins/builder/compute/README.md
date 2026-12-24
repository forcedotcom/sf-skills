# Salesforce Compute

Eight skills for working with Salesforce Compute apps using the `sf compute` CLI — scaffold, deploy, invoke, observe, scale, retrieve, and tear down, all through natural-language requests.

## Installation

Once Compute is available in the Salesforce public marketplace, install and activate it:

```text
/plugin marketplace add forcedotcom/sf-skills
/plugin install compute@salesforce
```

Confirm these eight skills in the refreshed host inventory before starting a task:

| Skill | Capability |
| --- | --- |
| `compute-setup` | Verify the sf CLI and `@salesforce/plugin-compute` are installed |
| `compute-develop` | Scaffold a new Compute app from a template |
| `compute-deploy` | Deploy or promote a Compute app to an org |
| `compute-observe` | Check app status, config vars, and runtime logs |
| `compute-scale` | Scale dyno capacity in response to a load symptom |
| `compute-retrieve` | Pull Compute app source metadata from an org |
| `compute-invoke` | Generate and run Apex that calls a deployed Compute app's operations |
| `compute-teardown` | Remove a Compute app and its org-side metadata |

Version 0.1.0 is the first public release.
This plugin adds no agents, commands, hooks, or MCP servers.

Elastic Compute is a beta service. The skills show its beta disclaimer once per session, before they do anything else.

## Requirements

- Salesforce CLI (`sf`) — [install](https://developer.salesforce.com/tools/salesforcecli)
- `@salesforce/plugin-compute` plugin — `sf plugins install @salesforce/plugin-compute`
- To scaffold new apps: sf 2.162.6 or later, or `@salesforce/plugin-templates` 57.10.0 or later — `sf plugins install @salesforce/plugin-templates`

## Example requests

- Check if my Compute setup is ready.
- Scaffold a new Python Compute app.
- Deploy my Compute app to production.
- Show me my Compute app's logs.
- My Compute app is running slow — what should I scale?
- Retrieve my Compute app's source metadata from the org.

Salesforce Development can recommend this plugin for matching tasks. Installation requires
user acceptance, followed by reload and a refreshed inventory. An installed Compute
plugin is excluded from installation recommendations.

## Testing

### Unit tests

From the repo root:

```bash
PYTHONDONTWRITEBYTECODE=1 python -m pytest plugins/builder/compute/scripts/test/ -v
```

### Plugin validators and test:gates

From the repo root:

```bash
npm run validate:plugins
npm run test:gates
```

### QA scenarios

End-to-end scenario tests for all eight skills live in `plugins/builder/compute/qa/qa-compute.js`. The script runs 28 scenarios in parallel using Claude Code's workflow runner.

Two mock sf binaries drive the non-real-org scenarios (both in `plugins/builder/compute/qa/mocks/`):

| Mock | Covers |
| --- | --- |
| `sf-plugin-missing.sh` | `sf` present, Compute plugin absent |
| `mock-sf-compute.sh` | Plugin installed, devbox org authenticated; blocks all mutating commands |

To run from a Claude Code session, ask:

> "Run the compute QA workflow at `plugins/builder/compute/qa/qa-compute.js`"

To run a subset of scenarios, name them:

> "Run the compute QA workflow at `plugins/builder/compute/qa/qa-compute.js` for scenarios develop-06 and observe-01"

The workflow sets up the mock binaries automatically before running. Mutating commands (`sf project deploy start`, `sf compute scale`, `sf project retrieve start`, `sf compute set config`/`unset config`) are blocked by the mock and logged to `/tmp/qa-compute-blocked.log`.

### Scenario IDs

| ID | Skill | What it tests |
| --- | --- | --- |
| `setup-01` | compute-setup | Both sf CLI and plugin present |
| `setup-02` | compute-setup | sf CLI missing |
| `setup-03` | compute-setup | sf present, plugin missing |
| `develop-01` | compute-develop | Open-ended service request (needs clarification) |
| `develop-02` | compute-develop | Generate request with plugin missing |
| `develop-03` | compute-develop | Scaffold Node.js service |
| `develop-04` | compute-develop | Scaffold Python service |
| `develop-05-java` | compute-develop | Unsupported language (Java) |
| `develop-05-go` | compute-develop | Unsupported language (Go) |
| `develop-05-ruby` | compute-develop | Unsupported language (Ruby) |
| `develop-05-php` | compute-develop | Unsupported language (PHP) |
| `develop-06` | compute-develop | Build + deploy handoff in one request |
| `develop-07` | compute-develop | Scaffold Node.js service (minimal prompt) |
| `develop-08` | compute-develop | Full service with user auth, ECA, and Apex |
| `deploy-01` | compute-deploy | Deploy with plugin missing |
| `deploy-02` | compute-deploy | Deploy from current directory (empty dir) |
| `deploy-03` | compute-deploy | Deploy with missing Procfile |
| `deploy-04` | compute-deploy | Full deploy with confirmation gate *(manual only — classifier blocks deploy.py unattended)* |
| `observe-01` | compute-observe | App status check |
| `observe-02` | compute-observe | List all apps |
| `observe-03` | compute-observe | Runtime log fetch and translation |
| `retrieve-01` | compute-retrieve | Retrieve with plugin missing |
| `retrieve-02` | compute-retrieve | Invalid app name |
| `retrieve-03` | compute-retrieve | Retrieve over an existing local copy (overwrite warning) |
| `retrieve-04` | compute-retrieve | Retrieve into an empty DX project |
| `scale-01` | compute-scale | Scale with plugin missing |
| `scale-02` | compute-scale | Scale from symptom description |
| `scale-03` | compute-scale | Scale with explicit dyno type *(manual only — classifier blocks scale.py unattended)* |
