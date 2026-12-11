# Offline validator setup

The skill's mandatory Phase 7 self-heal loop (see SKILL.md) needs an offline `.agent` validator to call between every Edit batch. The canonical validator is `@agentscript/agentforce` from the official Salesforce repo `salesforce/agentscript`. The skill ships the runner (`scripts/validate-agent.mjs`); you build the compiler it calls.

The skill **does not embed** the compiler because the upstream repo moves fast. Voice support alone changed twice in a few weeks (V2 voice and format-mixing errors by late October 2026, a voice-language fallback on November 12), so a pinned copy would go stale fast.

## Status of `@agentscript/agentforce` on npm

As of 2026-11-13, the package is **still not published to npm** (`npm view @agentscript/agentforce` returns 404). It's a workspace package inside `salesforce/agentscript`, so the workflow below clones and builds the monorepo.

**Once it ships to npm**, the preferred path is one line:

```bash
pnpm add @agentscript/agentforce
```

Update this guide and the runner's import when the package becomes available.

## One-time setup (clone + build)

### Prerequisites

| Tool | Version | Install |
|---|---|---|
| Node.js | **22** (the repo pins 22.22.1) | `nvm install 22`, or a Node 22 binary first on `PATH` |
| pnpm | 10+ | `npm install -g pnpm@10` |
| tree-sitter CLI | 0.25.x | `npm install -g tree-sitter-cli@0.25` |
| git | any recent | system |
| gh | any recent (for the freshness check) | `brew install gh` |

> **Node 24 doesn't work.** The native tree-sitter binding fails to compile against Node 24 headers. Build *and* run under Node 22. If your system Node is 24, put a Node 22 install first on `PATH` for these commands (for example `PATH=~/dev/node22/bin:$PATH`).

> **macOS note:** `brew install tree-sitter` installs only the C library, not the CLI. Use `npm install -g tree-sitter-cli@0.25` (above) or `brew install tree-sitter-cli`. If npm installs global packages to a custom prefix (`~/.npm-global/bin`), that directory has to be on `PATH` too, or `pnpm build` can't find `tree-sitter`.

### Clone and build

```bash
mkdir -p ~/dev
cd ~/dev
git clone https://github.com/salesforce/agentscript.git
cd agentscript
pnpm install --frozen-lockfile   # ~45s: deps + the parser-tree-sitter native binding
pnpm build                       # ~1m: builds every workspace package
```

Verify the build, and check that it knows V2 voice:

```bash
ls ~/dev/agentscript/packages/agentforce/dist/index.js
# expect: file exists
grep -q voice-version-mixing ~/dev/agentscript/packages/agentforce/dist/index.js && echo "V2 voice: ok"
# expect: V2 voice: ok
```

No `V2 voice: ok` means the build predates V2 voice support. It compiles a nested `modality voice` block to nothing and can't catch format mixing (Z09), so Phase 7.0 blocks on it. Pull and rebuild (below).

### Point the runner at it

The runner reads `AGENTSCRIPT_HOME` (default `~/dev/agentscript`):

```bash
export AGENTSCRIPT_HOME=~/dev/agentscript   # or wherever you built it
```

### Side-by-side builds (optional: a worktree per commit)

To compare two compiler versions (an engagement's known-good build and upstream HEAD, say) without disturbing your clone, build HEAD in a worktree and switch with `AGENTSCRIPT_HOME`:

```bash
cd ~/dev/agentscript
git fetch origin
git worktree add --detach ~/dev/agentscript-head origin/main
cd ~/dev/agentscript-head
pnpm install --frozen-lockfile
pnpm build
AGENTSCRIPT_HOME=~/dev/agentscript-head node <skill>/scripts/validate-agent.mjs your.agent
```

Remove it later with `git -C ~/dev/agentscript worktree remove ~/dev/agentscript-head`.

## Run it

From the skill's directory (or with the full path to `scripts/validate-agent.mjs`):

```bash
node scripts/validate-agent.mjs path/to/your.agent               # diagnostics
node scripts/validate-agent.mjs --dump-voice path/to/your.agent  # + the compiled voice config
```

Exit codes: `0` no errors, `1` errors, `2` usage error or validator not found. With `--dump-voice`, a `PUBLISH BLOCKER` also exits `1`.

Expected on a clean `.agent`:

```text
Summary: 0 error(s), N warning(s), N info
```

(A `topic` deprecation warning means the script still uses the old keyword; Z02 rewrites it. Info-level `unused-variable` is normal for variables introduced in early Phase 7 batches but referenced later.)

### `--dump-voice`

A clean compile doesn't prove the voice settings arrived (E008, silent failures). `--dump-voice` prints the compiled `modality_parameters`, then a summary of what reached the org-facing config:

```text
VOICE: V2 (voice2_config)
  voice_id (from persona_id): <catalog hash for this voice on v3>
  model.id: eleven_v3_conversational
  model.params: {"stability":0.6,"audio_tags":"true"}
  pronunciations: 1
  keywords: 2
  filler_sentences: 1
  languages: en_US
  additional_configs: —
  PUBLISH BLOCKER (outbound): persona_id is a placeholder. Look it up in the Voice Catalog for this model (H09).
```

Compare the counts against what the script wrote (Phase 7.5). `PUBLISH BLOCKER` means a placeholder `persona_id`, and it exits `1`: the file compiles and can be handed back with the placeholder flagged `[review needed]`, but it can't publish until the catalog ID is in; `CHECK` means a value that looks like an ElevenLabs voice ID rather than a catalog hash. A V1 (flat) block prints `VOICE: V1 (flat, legacy)` and the flat keys.

## Keeping it current

The upstream repo has **no release tags**, so compare commits, not tags.

```bash
git -C "$AGENTSCRIPT_HOME" log -1 --format='%h %cs'
gh api repos/salesforce/agentscript/commits/main --jq '.sha[0:7] + " " + .commit.committer.date[0:10]'
```

If they differ and your build is more than 30 days behind, rebuild:

```bash
cd ~/dev/agentscript
git pull
pnpm install --frozen-lockfile
pnpm build
```

Phase 7.0 prompts for this but doesn't block on it. It does block on the `voice-version-mixing` check above.

**The org can disagree with the open-source build.** The org's compiler and the open-source repo release on different schedules, so an org can run a release behind (or ahead of) your build. Example: a November 12, 2026 upstream change added a voice-language fallback and `endpointing_config: → min_wait_time_ms`, which an older org compiler rejects. When the two disagree, the org's compile wins: run Phase 7.7 (`sf agent validate authoring-bundle`) and follow the error catalog.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `pnpm install` fails on parser-tree-sitter | Missing tree-sitter CLI, or Node 24 | `npm install -g tree-sitter-cli@0.25`; build under Node 22 |
| `pnpm build` can't find `tree-sitter` | npm's global bin isn't on `PATH` | Add it (`npm config get prefix` + `/bin`) |
| `pnpm build` fails on tree-sitter generate | tree-sitter CLI too new (0.26.x+) | `npm install -g tree-sitter-cli@0.25.10` |
| `ERR_VM_DYNAMIC_IMPORT_CALLBACK_MISSING` from corepack | Old Node + corepack mismatch | `npm install -g pnpm@10` directly, skip corepack |
| Runner exits 2, "Validator not found" | `AGENTSCRIPT_HOME` wrong, or the build didn't finish | Check `$AGENTSCRIPT_HOME/packages/agentforce/dist/index.js` exists |
| Every file shows 1500+ errors | Pointed at source `.ts` instead of built `dist/index.js` | Use the shipped runner; it imports `dist/index.js` |
| "compileSource is not a function" | Build incomplete or stale | `pnpm build` again |
| A nested `modality voice` block compiles with no voice config | Build predates V2 voice | Rebuild at upstream HEAD (the `voice-version-mixing` check) |

## Why not embed the validator in the skill

Embedding a compiler pinned to one upstream commit would:

1. Go stale within weeks as `salesforce/agentscript` evolves.
2. Bloat the skill with ~1GB of `node_modules` and built artifacts.
3. Hide where the validator is actually coming from, which is bad for trust and debugging.
4. Make skill version bumps painful (every upstream change forces a skill release).

Cloning and building locally:
- Keeps users aware of where the dependency lives.
- Lets users update on their own cadence.
- Will be obsoleted cleanly when the npm package ships.

If you maintain the skill: `bash tests/run.sh --check` compiles every voice block in the docs and fixtures against your build (`scripts/check-voice-blocks.mjs`) and prints the upstream commit it ran against. Run it after rebuilding at a new upstream commit. When the npm package ships, update this doc, the runner's import and Phase 7.0 in one PR. The clone path becomes the fallback.
