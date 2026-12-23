#!/bin/bash
# QA mock: behaves like sf with @salesforce/plugin-compute installed and devbox org authenticated.
# Updated for CLI renames introduced in @salesforce/plugin-compute 2.x:
#   compute build output  → compute get build-log
#   compute logs          → compute get runtime-log
#   compute config get    → compute get config
#   compute config set    → compute set config  (blocked, mutating)
#   compute config unset  → compute unset config (blocked, mutating)
#   sf compute deploy     → sf project deploy start (blocked, mutating)
#   sf compute source retrieve → sf project retrieve start (blocked: writes local files)

# Blocked commands are logged here; override with QA_BLOCKED_LOG.
BLOCKED_LOG="${QA_BLOCKED_LOG:-/tmp/qa-compute-blocked.log}"

# Strip our own directory from PATH so the fallback exec finds the real sf.
_MOCK_DIR="$(cd "$(dirname "$0")" && pwd)"
_CLEAN_PATH=$(printf '%s' "$PATH" | tr ':' '\n' | grep -v "^${_MOCK_DIR}$" | tr '\n' ':' | sed 's/:$//')

CMD="$1"
shift

case "$CMD" in

  plugins)
    if [[ " $* " == *" --json "* ]]; then
      printf '[{"name":"@salesforce/plugin-compute","version":"2.0.0","type":"user","link":false}]\n'
      exit 0
    fi
    ;;

  org)
    SUBCMD="$1"; shift
    case "$SUBCMD" in
      list)
        if [[ " $* " == *" --json "* ]]; then
          printf '{"status":0,"result":{"nonScratchOrgs":[{"alias":"devbox","username":"dev@example.com","orgId":"00D000000000000AAA","connectedStatus":"Connected","isDefaultDevHubUsername":false,"isDefaultUsername":true}],"scratchOrgs":[]}}\n'
          exit 0
        fi
        ;;
    esac
    ;;

  project)
    SUBCMD="$1"; shift
    if [[ "$SUBCMD" == "deploy" || "$SUBCMD" == "retrieve" ]]; then
      MSG="BLOCKED by QA mock: sf project $SUBCMD $*"
      printf '%s\n' "$MSG" >&2
      printf '%s\n' "$(date -u +"%Y-%m-%dT%H:%M:%SZ") $MSG" >> "$BLOCKED_LOG"
      exit 1
    fi
    exec env PATH="$_CLEAN_PATH" sf project "$SUBCMD" "$@"
    ;;

  compute)
    SUBCMD="$1"; shift
    case "$SUBCMD" in

      # ── Mutating commands — blocked ──
      deploy|scale|source)
        MSG="BLOCKED by QA mock: sf compute ${SUBCMD} $*"
        printf '%s\n' "$MSG" >&2
        printf '%s\n' "$(date -u +"%Y-%m-%dT%H:%M:%SZ") $MSG" >> "$BLOCKED_LOG"
        exit 1
        ;;

      set|unset)
        # sf compute set config / sf compute unset config — mutating
        MSG="BLOCKED by QA mock: sf compute ${SUBCMD} $*"
        printf '%s\n' "$MSG" >&2
        printf '%s\n' "$(date -u +"%Y-%m-%dT%H:%M:%SZ") $MSG" >> "$BLOCKED_LOG"
        exit 1
        ;;

      get)
        RESOURCE="$1"; shift
        case "$RESOURCE" in
          build-log)
            # sf compute get build-log --name <n> --target-org <o> --json
            if [[ " $* " == *" --json "* ]]; then
              printf '{"status":0,"result":{"name":"ClaimsProcessor","buildStatus":"Succeeded","log":"Build completed successfully\nDependencies installed\nSlug compiled"}}\n'
              exit 0
            fi
            ;;
          runtime-log)
            # sf compute get runtime-log --name <n> --target-org <o>  (no --json, raw output)
            printf '2026-10-27T00:00:00Z app[web.1]: Processing started\n'
            printf '2026-10-27T00:00:01Z app[web.1]: dyno crashed\n'
            printf '2026-10-27T00:00:01Z heroku[web.1]: Error R14 (Memory quota exceeded)\n'
            printf '2026-10-27T00:00:02Z heroku[web.1]: sample#memory_total=220mb\n'
            printf '2026-10-27T00:00:03Z app[web.1]: app is healthy\n'
            exit 0
            ;;
          config)
            # sf compute get config [KEY] --name <n> --target-org <o>
            if [[ " $* " == *" --json "* ]]; then
              printf '{"status":0,"result":{"name":"ClaimsProcessor","values":{"DATABASE_URL":"postgres://example.com/db","STRIPE_KEY":"sk_test_placeholder"}}}\n'
              exit 0
            fi
            printf 'DATABASE_URL: postgres://example.com/db\nSTRIPE_KEY:   sk_test_placeholder\n'
            exit 0
            ;;
        esac
        ;;

      tail)
        # sf compute tail runtime-log --name <n> --target-org <o>  (streaming, bounded for QA)
        printf '2026-10-27T00:00:00Z app[web.1]: Processing started\n'
        printf '2026-10-27T00:00:01Z app[web.1]: Request received\n'
        printf '2026-10-27T00:00:02Z app[web.1]: Response sent 200\n'
        exit 0
        ;;

      display)
        # sf compute display --name <n> --target-org <o> --json
        # Title-case status values match what the real CLI returns; observe.py normalizes to upper.
        if [[ " $* " == *" --json "* ]]; then
          printf '{"status":0,"result":{"status":"Active","statusReason":null,"currentBuild":{"buildStatus":"Succeeded","error":null},"externalServiceRegistered":true,"formation":[{"type":"web","size":"dyno-1c-4gb","quantity":1}]}}\n'
          exit 0
        fi
        ;;

      list)
        # sf compute list config --name <n> --target-org <o> --json
        if [[ "$1" == "config" && " $* " == *" --json "* ]]; then
          printf '{"status":0,"result":{"name":"ClaimsProcessor","configVars":{"DATABASE_URL":"postgres://example.com/db","STRIPE_KEY":"sk_test_placeholder"}}}\n'
          exit 0
        fi
        # sf compute list --target-org <o> --json
        if [[ " $* " == *" --json "* ]]; then
          printf '{"status":0,"result":[{"name":"ClaimsProcessor","status":"Active","statusReason":null},{"name":"OrderProcessor","status":"Active","statusReason":null}]}\n'
          exit 0
        fi
        ;;

    esac
    ;;

esac

# Fallback: pass through to the real sf with our mock dir stripped from PATH.
exec env PATH="$_CLEAN_PATH" sf "$CMD" "$@"
