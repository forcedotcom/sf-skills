#!/usr/bin/env python3
"""sf_shim — shared, dependency-free cross-platform command-building primitives.

Extracted so sf_context.py and sf_telemetry.py share ONE definition of the Windows
batch-shim invocation and the cmd.exe metacharacter refusal sets, instead of the
byte-for-byte duplicate that had already drifted (sf_telemetry's copy gated the shim
branch on os.name, inlined the metachar check, and called shutil.which directly).
This module imports nothing from either consumer, so it breaks the circular-import
excuse that motivated the duplication. The bash deploy gate keeps the SAME arg set.

It also holds the one lexical shell scanner (`scan_sf`) that both the Codex shell hook
and the deploy gate use to find literal CLI calls, their verb and their target org.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass
from typing import NamedTuple

# A resolved path ending in one of these is a Windows batch shim that must be
# launched through cmd.exe rather than exec'd directly.
_WINDOWS_SHIM_SUFFIXES = (".cmd", ".bat")

# cmd.exe re-parses the command line it is handed, so these characters keep shell
# meaning inside a batch-shim invocation even though we pass an argv array
# (list2cmdline quotes spaces/quotes, not these). We refuse them on the shim path
# instead of trying to quote them — a fully-correct cmd.exe quoter is notoriously
# hard, and every legitimate caller passes fixed subcommands/flags plus an org
# alias, none of which contain these.
#
# Two sets: ARGS are fully controlled (subcommands/flags/aliases) so we reject the
# widest set, including `(` `)` (grouping) and `!` (delayed expansion). The resolved
# shim PATH is system-provided and legitimately contains `(`/`)` (e.g.
# "C:\\Program Files (x86)\\..."), so its guard omits those — but still rejects the
# chars cmd.exe reparses even inside quotes (`%`, `!`), the quote-breaker (`"`), and
# the redirection/chaining set.
_CMD_ARG_METACHARACTERS = ("&", "|", "<", ">", "^", "%", '"', "!", "(", ")", "\n", "\r")
_CMD_PATH_METACHARACTERS = ("&", "|", "<", ">", "^", "%", '"', "!", "\n", "\r")


def _contains_any(value: str, chars) -> bool:
    return any(ch in value for ch in chars)


def is_windows_shim(path: str) -> bool:
    """True when a resolved path is a Windows batch shim needing a cmd wrapper."""
    return path.lower().endswith(_WINDOWS_SHIM_SUFFIXES)


def build_argv(resolved: str, args: list | None = None) -> list | None:
    """Given an ALREADY-RESOLVED executable path, return the spawnable argv, or None
    (fail closed) on the shim path when a cmd metacharacter would be reparsed.

    Resolution (NAME -> path) stays with each caller so their own resolver mocks
    keep working; this shared helper owns only the drift-prone shim-wrapping + the
    metacharacter refusal that had already diverged between the two copies.

    - A `.cmd`/`.bat` shim -> [COMSPEC, "/c", resolved, *args] (COMSPEC from env,
      fallback "cmd.exe"). Passing an argv array preserves argv boundaries but is NOT
      injection-proof for a batch shim (cmd.exe re-parses the serialized line), so we
      REFUSE (None) if the resolved shim PATH holds a reparse-dangerous char or any
      ARG holds a cmd metacharacter — rather than attempt an error-prone quoter.
    - Anything else -> [resolved, *args] for a direct shell=False spawn.
    """
    args = list(args) if args else []
    if is_windows_shim(resolved):
        if _contains_any(resolved, _CMD_PATH_METACHARACTERS) or any(
            _contains_any(str(a), _CMD_ARG_METACHARACTERS) for a in args
        ):
            return None
        comspec = os.environ.get("COMSPEC", "cmd.exe")
        return [comspec, "/c", resolved, *args]
    return [resolved, *args]


# Host-provided session ids become private runtime-file keys; anything else is
# ignored so correlation fails closed instead of sharing a global namespace.
_HOST_SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def host_session_id(
    explicit: object = "", client: str = "claude", environ: dict | None = None
) -> str:
    """Resolve one host session identity with a single precedence order.

    An explicit event/argument id wins. Otherwise Codex uses the per-thread
    ``CODEX_THREAD_ID`` before the root-shared ``CODEX_SESSION_ID`` so subagent
    threads never share consent or telemetry state with the root thread, and
    Claude Code uses ``CLAUDE_CODE_SESSION_ID``. The first present environment
    value decides; an invalid one resolves to "" rather than falling through.
    """
    if isinstance(explicit, str) and explicit:
        return explicit
    env = os.environ if environ is None else environ
    names = (
        ("CODEX_THREAD_ID", "CODEX_SESSION_ID")
        if client == "codex"
        else ("CLAUDE_CODE_SESSION_ID",)
    )
    for name in names:
        value = env.get(name, "")
        if value:
            return (
                value
                if isinstance(value, str) and _HOST_SESSION_ID.fullmatch(value)
                else ""
            )
    return ""


def no_color_env() -> dict:
    """Child env with color forced off. Claude Code exports FORCE_COLOR=3 to hook
    processes, and `sf ... --json` then emits ANSI-colorized JSON even when piped, so
    the JSON parse silently fails (forcedotcom/sf-skills#349). The bash deploy gate
    sets the same two variables in sf_cli().

    Also sets SF_DISABLE_LOG_FILE=true: every caller is a read-only probe, and the sf
    core logger otherwise writes ~/.sf/sf-<date>.log, which fails EPERM/EACCES under
    a Codex workspace-write sandbox or a root-owned ~/.sf and makes the probe report
    the CLI, Code Analyzer, or default org as missing. Never use this env for
    commands that write (auth, config set, deploy); they keep the caller's env."""
    return {**os.environ, "FORCE_COLOR": "0", "NO_COLOR": "1", "SF_DISABLE_LOG_FILE": "true"}


# subprocess.CREATE_NO_WINDOW, spelled out because the subprocess constant only
# exists on Windows builds of Python.
_CREATE_NO_WINDOW = 0x08000000


def no_window_kwargs() -> dict:
    """Spawn kwargs that keep a console child (`cmd.exe /c sf.cmd`, npm, node) from
    opening a console window on Windows. A hook process without a console of its
    own (the DETACHED telemetry sender, or a hook its host launched without one)
    otherwise gives every such child a new, visible cmd.exe window. Output is
    captured through pipes, so the child needs no console. Empty off Windows, so
    POSIX spawns are unchanged."""
    return {"creationflags": _CREATE_NO_WINDOW} if os.name == "nt" else {}


_ASSIGNMENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*=')
_REDIRECT = re.compile(r'(?:[<>]+[&|]?|&>+)')
_SEPARATOR_CHARS = '();|&'
# Tokens that can precede the executed command in a segment. Wrappers in
# _ARG_WRAPPERS may carry their own options, so the CLI name is searched after them.
_PREFIXES = frozenset({'!', '{', '}', 'command', 'exec', 'builtin', 'time', 'env', 'nohup',
                       'setsid', 'sudo', 'nice', 'timeout', 'xargs', 'watch', 'stdbuf',
                       'ionice', 'unbuffer',
                       'if', 'elif', 'while', 'until', 'then', 'else', 'do'})
_ARG_WRAPPERS = frozenset({'command', 'exec', 'env', 'nohup', 'setsid', 'sudo', 'nice',
                           'time', 'timeout', 'xargs', 'watch', 'stdbuf', 'ionice',
                           'unbuffer'})
_SHELLS = frozenset({'bash', 'sh', 'zsh', 'dash', 'ksh'})
_SHELL_COMMAND_OPTION = re.compile(r'-[A-Za-z]*c[A-Za-z]*')
# Interpreters that run code delivered as an argument, `env -S` (which re-splits a
# string into a command) and `find -exec` (which runs a nested command) are as opaque
# to the lexical scan as `sh -c`.
_INTERPRETERS = re.compile(r'(?:python[0-9.]*|node|nodejs|deno|bun|perl|ruby|php)')
_INTERPRETER_CODE_OPTION = re.compile(r'-[A-Za-z]*[ce][A-Za-z]*|--eval|--command|--print')
_ENV_SPLIT_OPTION = re.compile(r'-[A-Za-z]*S[A-Za-z]*|--split-string(?:=.*)?')
_FIND_EXEC_OPTION = re.compile(r'-(?:exec|execdir|ok|okdir)')
_COMMAND_ID = re.compile(r'[A-Za-z][A-Za-z0-9-]*(?::[A-Za-z][A-Za-z0-9-]*)+')
_NPX_CLI = re.compile(r'@salesforce/cli(?:@\S*)?')
_LITERAL_ORG = re.compile(r'[^$`\'"\\\x00\r\n]+')
_TARGET_FLAGS = ('--target-org', '--targetusername')

# Alternate spellings of the deploy/delete commands, longest first.
_COMMAND_ALIASES = (
    (('force', 'source', 'deploy', 'report'), ('project', 'deploy', 'report')),
    (('force', 'source', 'deploy', 'cancel'), ('project', 'deploy', 'cancel')),
    (('force', 'mdapi', 'deploy', 'report'), ('project', 'deploy', 'report')),
    (('force', 'mdapi', 'deploy', 'cancel'), ('project', 'deploy', 'cancel')),
    (('deploy', 'metadata', 'validate'), ('project', 'deploy', 'validate')),
    (('deploy', 'metadata', 'quick'), ('project', 'deploy', 'quick')),
    (('deploy', 'metadata', 'cancel'), ('project', 'deploy', 'cancel')),
    (('deploy', 'metadata', 'report'), ('project', 'deploy', 'report')),
    (('deploy', 'metadata', 'resume'), ('project', 'deploy', 'resume')),
    (('deploy', 'metadata', 'preview'), ('project', 'deploy', 'preview')),
    (('force', 'source', 'deploy'), ('project', 'deploy', 'start')),
    (('force', 'source', 'push'), ('project', 'deploy', 'start')),
    (('force', 'source', 'delete'), ('project', 'delete', 'source')),
    (('force', 'mdapi', 'deploy'), ('project', 'deploy', 'start')),
    (('deploy', 'metadata'), ('project', 'deploy', 'start')),
)

# Raw-text sign of a deploy/delete, used only to refuse commands whose execution
# the lexical scan cannot follow (see scan_sf's `opaque`).
SF_MUTATION_HINT = re.compile(
    r'(?:\b(?:sf|sfdx)(?:\.cmd|\.exe)?\b|@salesforce/cli)'
    r'(?:\S*\s+deploy\b'
    r'|.*?(?:\bproject\b.*?(?<!\w)(?<!\w-)(?:deploy|delete)(?!-?\w)'
    r'|\bproject:(?:deploy|delete)\b'
    r'|\bdeploy[:\s]+metadata\b'
    r'|\bforce[:\s]+(?:source[:\s]+(?:deploy|delete|push)|mdapi[:\s]+deploy)\b))',
    re.IGNORECASE | re.DOTALL,
)


class SfCall(NamedTuple):
    """One literal CLI invocation in command position."""
    argv: list    # normalized: argv[0] == 'sf', alias spellings mapped to `project ...`
    prefix: list  # assignments and wrapper tokens before the CLI name
    xargs: bool   # run through xargs, whose stdin can append arguments


class SfScan(NamedTuple):
    calls: list
    segments: list  # every command segment's tokens, redirections removed
    unparsed: bool  # a line could not be lexed and was split on whitespace
    opaque: bool    # some execution the lexer cannot follow (eval, sh -c, `...`, ...)
    # A segment looks like a deploy/delete but holds no literal CLI call: an unknown wrapper,
    # or text that only mentions one. Judged per segment, so a traceable call elsewhere in
    # the line never vouches for it.
    untraced: bool = False
    # A deploy/delete call sits inside a construct that can run it more than once (a
    # loop, a function body, `watch`), so one confirmation or one verification could
    # cover several executions.
    repeating: bool = False


def _strip_suffix(value: str, suffix: str) -> str:
    return value[:-len(suffix)] if suffix and value.endswith(suffix) else value


def _command_name(token: str) -> str:
    name = token.replace(chr(92), '/').rsplit('/', 1)[-1].lower()
    for suffix in ('.cmd', '.exe', '.bat'):
        name = _strip_suffix(name, suffix)
    return name


_PUNCTUATION = '();<>|&'
# Private-use stand-ins for punctuation that is quoted or escaped, so the lexer sees an
# ordinary word and the argument is not mistaken for a separator or redirection.
_PROTECTED = {char: chr(0xE000 + index) for index, char in enumerate(_PUNCTUATION)}
_UNPROTECT = {value: key for key, value in _PROTECTED.items()}


def _protect_punctuation(text: str) -> str:
    """Hide punctuation that bash treats as an ordinary character.

    Walks the text the way bash does: outside quotes a backslash escapes the next
    character (so `\\\\;` is an escaped backslash followed by a real separator), and a
    quoted run made only of punctuation (`";"`) is a word, not a separator. Everything
    else is left for the lexer.
    """
    out, index, length = [], 0, len(text)
    while index < length:
        char = text[index]
        if char == '\\' and index + 1 < length:
            following = text[index + 1]
            if following in _PROTECTED:
                out.append('\x00' + _PROTECTED[following])
            else:
                out.append(char + following)
            index += 2
        elif char in '"\'':
            end = index + 1
            while end < length and text[end] != char:
                end += 2 if char == '"' and text[end] == '\\' else 1
            if end >= length:
                out.append(text[index:])
                break
            content = text[index + 1:end]
            if content and all(item in _PROTECTED for item in content):
                out.append('\x00' + ''.join(_PROTECTED[item] for item in content))
            else:
                out.append(text[index:end + 1])
            index = end + 1
        else:
            out.append(char)
            index += 1
    return ''.join(out)


def _lex(text: str) -> list:
    tokens = _lex_protected(_protect_punctuation(text))
    # A protected word keeps a leading NUL, so it never reads as punctuation.
    return [''.join(_UNPROTECT.get(char, char) for char in token) for token in tokens]


def _lex_protected(text: str) -> list:
    lex = shlex.shlex(text, posix=True, punctuation_chars=_PUNCTUATION)
    lex.whitespace_split = True
    # Bash only starts a comment at a word boundary; a mid-word `#` (URLs) is
    # literal. Reading comment text as words over-matches, the safe direction.
    lex.commenters = ''
    return list(lex)


def _fallback_tokens(text: str) -> list:
    tokens: list[str] = []
    for line in text.split("\n"):
        tokens.extend(word.strip("'\"") for word in line.split())
        tokens.append(";")
    return [token for token in tokens if token]


class _State:
    def __init__(self):
        self.segments = []
        self.unparsed = False
        self.opaque = False


def _add_segments(tokens: list, state: _State) -> list:
    """Split one logical line into segments; return its pending heredocs."""
    heredocs = []
    current: list[str] = []
    fed = False
    redirect = heredoc = False
    for token in [*tokens, ";"]:
        if _REDIRECT.fullmatch(token):
            if current and current[-1].isdigit():
                current.pop()
            if token == "<<<":
                state.opaque = True
            redirect, heredoc = True, token == "<<"
            continue
        if redirect:
            if heredoc:
                strip_tabs = token.startswith("-")
                heredocs.append((token[1:] if strip_tabs else token, strip_tabs))
                fed = True
            redirect = False
            continue
        if token and all(c in _SEPARATOR_CHARS for c in token):
            if current:
                state.segments.append((current, fed))
            current, fed = [], False
        else:
            current.append(token)
    return heredocs


def _scan_text(text: str, heredoc_bodies: str, depth: int, state: _State) -> None:
    lines = text.split('\n')
    index, buffer = 0, None
    while index < len(lines):
        buffer = lines[index] if buffer is None else buffer + '\n' + lines[index]
        index += 1
        try:
            tokens = _lex(buffer)
        except ValueError:
            if index < len(lines):
                continue  # a quoted newline: the logical line continues
            tokens = _fallback_tokens(buffer)
            state.unparsed = True
        buffer = None
        for delimiter, strip_tabs in _add_segments(tokens, state):
            body = []
            while index < len(lines):
                line = lines[index]
                index += 1
                if (line.lstrip('\t') if strip_tabs else line) == delimiter:
                    break
                body.append(line)
            if heredoc_bodies == 'scan' and depth < 2:
                _scan_text('\n'.join(body), heredoc_bodies, depth + 1, state)


def _normalize_sf(args: list) -> list:
    words = []
    for index, token in enumerate(args):
        if token.startswith('-'):
            words.extend(args[index:])
            break
        words.extend(token.split(':') if _COMMAND_ID.fullmatch(token) else [token])
    lowered = [word.lower() for word in words]
    for alias, canonical in _COMMAND_ALIASES:
        if tuple(lowered[:len(alias)]) == alias:
            return ['sf', *canonical, *words[len(alias):]]
    if lowered[:1] == ['deploy'] and (len(words) == 1 or words[1].startswith('-')):
        return ['sf', 'project', 'deploy', 'start', *words[1:]]
    return ['sf', *words]


def _segment_is_opaque(tokens: list, command: list, fed: bool) -> bool:
    name = _command_name(command[0]) if command else ''
    if name in {'eval', 'source', '.', 'xargs'}:
        return True
    if name in _SHELLS and (fed or not any(not t.startswith('-') for t in command[1:])):
        return True  # a shell reading a heredoc or stdin
    if command and '$' in command[0]:
        return True  # a variable in command position can name the CLI
    for index, token in enumerate(tokens):
        word = _command_name(token)
        later = tokens[index + 1:]
        if word in {'eval', 'xargs'}:
            return True
        if word in _SHELLS and any(_SHELL_COMMAND_OPTION.fullmatch(t) for t in later):
            return True
        if _INTERPRETERS.fullmatch(word) and any(_INTERPRETER_CODE_OPTION.fullmatch(t) for t in later):
            return True
        if word == 'env' and any(_ENV_SPLIT_OPTION.fullmatch(t) for t in later):
            return True
        if word == 'find' and any(_FIND_EXEC_OPTION.fullmatch(t) for t in later):
            return True
    return False


def _sf_call(tokens: list) -> tuple:
    """Return (SfCall or None, command tokens after prefixes)."""
    current, prefix, xargs = list(tokens), [], False
    while current and (_ASSIGNMENT.match(current[0]) or _command_name(current[0]) in _PREFIXES):
        name = _command_name(current[0])
        prefix.append(current.pop(0))
        xargs = xargs or name == 'xargs'
        if name in _ARG_WRAPPERS:
            for index, arg in enumerate(current):
                if _command_name(arg) in {'sf', 'sfdx', 'npx'}:
                    prefix.extend(current[:index])
                    current = current[index:]
                    break
    if not current:
        return None, current
    name = _command_name(current[0])
    if name in {'sf', 'sfdx'}:
        return SfCall(_normalize_sf(current[1:]), prefix, xargs), current
    if name == 'npx':
        for index, arg in enumerate(current[1:], 1):
            # `npx sf ...`/`npx sfdx ...` name the CLI's binary; `npx @salesforce/cli ...`
            # (optionally followed by the binary name) names its package.
            if _NPX_CLI.fullmatch(arg) or _command_name(arg) in {'sf', 'sfdx'}:
                rest = current[index + 1:]
                if _NPX_CLI.fullmatch(arg) and rest and _command_name(rest[0]) in {'sf', 'sfdx'}:
                    rest = rest[1:]
                return SfCall(_normalize_sf(rest), prefix, xargs), current
            if not arg.startswith('-'):
                break
    return None, current


_OPAQUE_MUTATION_WORD = re.compile(r'\b(?:deploy|delete|force:source:push)\b', re.IGNORECASE)
# `name()` followed by a brace or subshell body; the lexer drops the empty parentheses.
_FUNCTION_DEFINITION = re.compile(r'[\w.:@-]\s*\(\s*\)')
_LOOP_WORDS = frozenset({'while', 'until', 'for', 'select', 'function'})
_CLI_NAMES = frozenset({'sf', 'sfdx', 'npx'})


def _runs_repeatedly(tokens: list) -> bool:
    """Whether `watch` wraps the CLI call in this segment."""
    for token in tokens:
        name = _command_name(token)
        if name in _CLI_NAMES:
            return False
        if name == 'watch':
            return True
    return False


def _in_repeat_construct(segments: list, index: int) -> bool:
    """Whether the segment is inside a loop or a function body.

    The lexer flattens nesting, so any loop keyword or function definition earlier in the
    line is treated as enclosing the call; over-matching only denies a command that can be
    rewritten as one plain call.
    """
    for position in range(index):
        head = segments[position][:1]
        if head and head[0] in _LOOP_WORDS:
            return True
        # `name(){ ... }`: a lone word followed by a brace group.
        if (len(segments[position]) == 1 and position + 1 < len(segments)
                and segments[position + 1][:1] == ['{']):
            return True
    return False


def scan_sf(command: str, *, heredoc_bodies: str = 'skip') -> SfScan:
    """Lexically scan a shell command for literal CLI calls in command position.

    ``heredoc_bodies='skip'`` treats heredoc bodies as data (a script being
    written); ``'scan'`` also reads them as commands. Expansion, evaluation and
    interpreter-delivered commands are not followed; they set ``opaque``.
    """
    if not isinstance(command, str):
        command = ''
    text = command.replace('\\\n', '').replace("$'", "'").replace('$"', '"')
    state = _State()
    _scan_text(text, heredoc_bodies, 0, state)
    opaque = state.opaque or any(mark in text for mark in ('`', '$(', '<(', '>('))
    calls = []
    untraced = repeating = False
    segments = [tokens for tokens, _ in state.segments]
    for index, (tokens, fed) in enumerate(state.segments):
        call, rest = _sf_call(tokens)
        if call is not None:
            calls.append(call)
            if mutation_verb(call.argv) and (
                    _in_repeat_construct(segments, index) or _runs_repeatedly(tokens)):
                repeating = True
        else:
            if _segment_is_opaque(tokens, rest, fed):
                opaque = True
            if mutation_hint(' '.join(tokens)):
                untraced = True
    if not repeating and _FUNCTION_DEFINITION.search(text) and any(
            mutation_verb(call.argv) for call in calls):
        repeating = True
    # An execution the lexer cannot follow, next to a deploy/delete word, is refused even
    # when quote-splitting or a variable keeps the text from reading as an `sf` call.
    if opaque and any(_OPAQUE_MUTATION_WORD.search(token)
                      for tokens in segments for token in tokens):
        untraced = True
    return SfScan(calls, segments, state.unparsed, opaque, untraced, repeating)


def literal_sf_commands(command: str) -> list:
    """Normalized argv of each literal CLI call in shell command position."""
    return [call.argv for call in scan_sf(command).calls]


# A heredoc operator and its delimiter word (`<<EOF`, `<<-'EOF'`, `<< "EOF"`, `<<\EOF`).
_HEREDOC_OPERATOR = re.compile(
    r'<<(-?)[ \t]*(?:\'([^\'\n]*)\'|"([^"\n]*)"|\\?([^\s;&|<>()\'"`]+))')
# Deeper nesting stops the walk (fail open) instead of recursing without bound.
_MAX_SUBSTITUTION_DEPTH = 8
# `case`, `in` and `esac` as whole words, so the walk can tell a case pattern's `)` from
# the `)` that closes a `$(...)`.
_CASE_WORD = re.compile(r'(case|in|esac)(?![\w./-])')
_CASE_WORD_BOUNDARY = ' \t\n;&|({'
# Reserved words after which the next word is still in command position.
_COMMAND_KEYWORDS = ('then', 'do', 'else', 'elif', '!', '{')
# `esac` in pattern position is a pattern only when another alternative follows (`esac|x)`).
# A bare `esac)` is the end of the `case` inside a `$(...)`. `esac)` as a lone pattern is not
# recognized, so for that contrived form the walk still ends at the pattern's `)`.
_PATTERN_CONTINUES = re.compile(r'[ \t]*\|')


def _skip_heredoc_bodies(text: str, index: int, pending: list) -> int:
    """From the newline at `index`, skip each pending heredoc body; return the next index."""
    index += 1
    for delimiter, strip_tabs in pending:
        while index < len(text):
            end = text.find('\n', index)
            end = len(text) if end < 0 else end
            line = text[index:end]
            index = end + 1
            if (line.lstrip('\t') if strip_tabs else line) == delimiter:
                break
    pending.clear()
    return min(index, len(text))


def _at_command_start(text: str, index: int, pattern_close: int = -1) -> bool:
    """Whether the word at `index` is in command position, where bash reads `case` and
    `esac` as reserved words.

    That is at the start of the text, after a separator or `(`, right after the case
    pattern `)` at `pattern_close`, or after a `then`/`do`/`else`/`elif`/`!`/`{` that is
    itself in command position. After any other word it is an argument (`echo then case`),
    and text joined to it (`{case,x}`) makes it part of a longer word.
    """
    while True:
        last = index - 1
        while last >= 0 and text[last] in ' \t':
            last -= 1
        if last < 0 or text[last] in ';&|(\n' or last == pattern_close:
            return True
        if last == index - 1:
            return False
        keyword = next((
            keyword for keyword in _COMMAND_KEYWORDS
            if text.endswith(keyword, 0, last + 1)
            and (last + 1 == len(keyword) or text[last - len(keyword)] in _CASE_WORD_BOUNDARY)),
            None)
        if keyword is None:
            return False
        index = last + 1 - len(keyword)  # that keyword must be in command position too


def _backtick_walk(text: str, index: int, bodies: list, depth: int) -> int | None:
    """Record the backtick substitution opening at `index`; return the index past its close."""
    end = index + 1
    while end < len(text) and text[end] != "`":
        end += 2 if text[end] == "\\" else 1
    if end >= len(text):
        return None
    body = text[index + 1 : end]
    bodies.append(body)
    if depth < _MAX_SUBSTITUTION_DEPTH:
        _substitution_walk(body, 0, None, bodies, depth + 1)
    return end + 1


def _paren_walk(text: str, index: int, bodies: list, depth: int) -> int | None:
    """Record the `$(...)`, `<(...)` or `>(...)` opening at `index`; return the index past its `)`."""
    if depth >= _MAX_SUBSTITUTION_DEPTH:
        return None
    end = _substitution_walk(text, index + 2, ")", bodies, depth + 1)
    if end is not None:
        bodies.append(text[index + 2 : end - 1])
    return end


def _double_quoted_walk(text: str, index: int, bodies: list, depth: int) -> int | None:
    """Walk a double-quoted string from just past its `"`; return the index past its close."""
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
        elif char == '"':
            return index + 1
        elif char == "`":
            next_index = _backtick_walk(text, index, bodies, depth)
            if next_index is None:
                return None
            index = next_index
        elif text.startswith("$(", index):
            next_index = _paren_walk(text, index, bodies, depth)
            if next_index is None:
                return None
            index = next_index
        else:
            index += 1
    return None


@dataclass
class _CaseState:
    phase: str
    depth: int = 0


def _substitution_walk(
    text: str, index: int, closer: str | None, bodies: list, depth: int
) -> int | None:
    """Walk shell text in command context, appending each command substitution body.

    `closer` is `)` inside a `$(...)` body, whose index-past-the-close is returned, or
    None at the top level. Returns None when a quote, substitution or the closer never
    terminates. Heredoc bodies are skipped line by line, the way bash reads them, so an
    apostrophe or `)` in one cannot unbalance the walk. A `case` pattern's `)` is not the
    closer: `cases` tracks each open `case` by phase and extglob depth; the phase is
    `head` (before `in`), `pattern` (up to the pattern's `)`) or `body` (up to `;;`/`esac`).
    `case`, and `esac` inside a body, count only in command position, so an argument such
    as `echo then case in` or `echo esac` leaves the tracking alone.
    """
    length, parens, pattern_close = len(text), 0, -1
    pending: list[tuple[str, bool]] = []
    cases: list[_CaseState] = []
    while index < length:
        char = text[index]
        heredoc = _HEREDOC_OPERATOR.match(text, index) if char == "<" else None
        word = (
            _CASE_WORD.match(text, index)
            if char in "cie" and (index == 0 or text[index - 1] in _CASE_WORD_BOUNDARY)
            else None
        )
        if char == "\\":
            index += 2
        elif text.startswith("$'", index):
            index += 2  # ANSI-C quoting: a backslash escapes the next character
            while index < length and text[index] != "'":
                index += 2 if text[index] == "\\" else 1
            if index >= length:
                return None
            index += 1
        elif char == "'":
            end = text.find("'", index + 1)
            if end < 0:
                return None
            index = end + 1
        elif char == '"':
            next_index = _double_quoted_walk(text, index + 1, bodies, depth)
            if next_index is None:
                return None
            index = next_index
        elif char == "`":
            next_index = _backtick_walk(text, index, bodies, depth)
            if next_index is None:
                return None
            index = next_index
        elif text.startswith(("$(", "<(", ">("), index):
            next_index = _paren_walk(text, index, bodies, depth)
            if next_index is None:
                return None
            index = next_index
        elif heredoc and not text.startswith("<<<", index):
            delimiter = next(
                group for group in heredoc.groups()[1:] if group is not None
            )
            pending.append((delimiter, bool(heredoc.group(1))))
            index = heredoc.end()
        elif char == "\n":
            index = _skip_heredoc_bodies(text, index, pending) if pending else index + 1
        elif char == "#" and (index == 0 or text[index - 1] in " \t\n;&|("):
            end = text.find("\n", index)
            index = length if end < 0 else end
        elif word:
            keyword, index = word.group(1), word.end()
            top = cases[-1] if cases else None
            if keyword == "case":
                if _at_command_start(text, word.start(), pattern_close):
                    cases.append(_CaseState("head"))
            elif keyword == "in":
                if top and top.phase == "head":
                    top.phase = "pattern"
            elif top and (
                (top.phase == "pattern" and not _PATTERN_CONTINUES.match(text, index))
                or (
                    top.phase == "body"
                    and _at_command_start(text, word.start(), pattern_close)
                )
            ):
                cases.pop()
        elif (
            char == ";"
            and cases
            and cases[-1].phase == "body"
            and text.startswith((";;", ";&"), index)
        ):
            cases[-1].phase = "pattern"
            index += 3 if text.startswith(";;&", index) else 2
        elif char == "(":
            if not (cases and cases[-1].phase == "pattern"):
                parens += 1
            elif index and text[index - 1] in "@?*+!":
                cases[-1].depth += 1  # extglob group inside the pattern
            index += 1  # any other `(` there is the pattern's optional leading one
        elif char == ")":
            top = cases[-1] if cases else None
            if top and top.phase == "pattern":
                if top.depth:
                    top.depth -= 1
                else:
                    top.phase, pattern_close = "body", index
            elif not parens and closer:
                return index + 1
            else:
                parens = max(parens - 1, 0)
            index += 1
        else:
            index += 1
    return None if closer else length


def command_substitutions(command: str) -> list:
    """Bodies of the substitutions bash would run, nested ones included.

    Covers `$(...)` and backticks, unquoted or in double quotes, and unquoted `<(...)`
    and `>(...)` process substitutions. Single-quoted text, escaped characters, comments
    and heredoc bodies are data, as they are to bash. The walk stops at the first quote or
    substitution that never closes; bodies found before that point are kept.
    """
    bodies: list = []
    if isinstance(command, str):
        _substitution_walk(command.replace('\\\n', ''), 0, None, bodies, 0)
    return bodies


def executed_sf_commands(command: str) -> list:
    """`literal_sf_commands`, plus the calls inside the command substitutions bash would run.

    `scan_sf` already sees an unquoted `$(...)`. This also follows a `$(...)` inside double
    quotes and backticks anywhere, which the lexer reads as one word, and process
    substitutions, whose command the lexer puts after another command word. Duplicates
    are dropped.
    """
    found: list = []
    for text in (command, *command_substitutions(command)):
        for argv in literal_sf_commands(text):
            if argv not in found:
                found.append(argv)
    return found


# PowerShell statement separators. `(`/`)` group a pipeline and `{`/`}` open a script
# block; each starts a new command, so both read as separators here.
_PS_SEPARATORS = ';|(){}\n'
# Words before the command name that do not change which command runs: the call
# operator (`& sf ...`) and dot-sourcing (`. sf ...`).
_PS_CALL_OPERATORS = frozenset({'&', '.'})
# A variable assignment before the command (`$r = sf ...`, `$env:X=sf ...`): the
# variable, an optional `=` glued to it, and whatever followed the `=` in the same word.
_PS_ASSIGNMENT = re.compile(r'\$[\w:]+(?:\[[^\]]*\])?(?:[-+*/]?=(.*))?', re.DOTALL)
_PS_ASSIGNMENT_OPERATOR = re.compile(r'[-+*/]?=')
# Private-use marker on a word that opened with a quote (stripped before matching).
_PS_QUOTED = chr(0xE100)
# What may follow a bare word such as the stop-parsing token `--%` (`''` is the end).
_PS_WORD_END = ('', ' ', '\t', '\n', '\r')


def _ps_quoted(text: str, index: int, bodies: list, depth: int) -> tuple:
    """Read a PowerShell quoted string at `index`; return (content, next index).

    Single quotes are literal (`''` is one quote). Double quotes take backtick escapes
    and `""`, and a `$(...)` inside them runs, so its body is collected. An unclosed
    quote reads to the end: PowerShell rejects that command, so nothing runs.
    """
    quote, out, index = text[index], [], index + 1
    while index < len(text):
        char = text[index]
        if char == quote:
            if text[index + 1:index + 2] == quote:
                out.append(quote)
                index += 2
                continue
            return ''.join(out), index + 1
        if quote == '"' and char == '`' and index + 1 < len(text):
            out.append(text[index + 1])
            index += 2
            continue
        if quote == '"' and text.startswith('$(', index):
            index = _ps_subexpression(text, index + 1, bodies, depth)
            out.append('$')
            continue
        out.append(char)
        index += 1
    return ''.join(out), index


def _ps_subexpression(text: str, index: int, bodies: list, depth: int) -> int:
    """From the `(` at `index`, collect the body up to its matching `)`; return the next index."""
    start, level, index = index + 1, 1, index + 1
    while index < len(text) and level:
        char = text[index]
        if char in '\'"':
            _, index = _ps_quoted(text, index, [], depth)
            continue
        if char == '`':
            index += 2
            continue
        level += {'(': 1, ')': -1}.get(char, 0)
        index += 1
    if depth < _MAX_SUBSTITUTION_DEPTH:
        bodies.append(text[start:index - 1 if not level else index])
    return index


def _ps_here_string(text: str, index: int, bodies: list, depth: int) -> int | None:
    """Skip a here-string (`@'`/`@"` then a newline) at `index`; return the next index.

    Its body is data. In an `@"` here-string a `$(...)` still runs, so its body is
    collected, unless a backtick escapes its `$` (`` `$(...) `` is literal text).
    Returns None when `index` does not open a here-string.
    """
    quote = text[index + 1 : index + 2]
    if quote not in ('"', "'") or text[index + 2 : index + 3] not in ("\n", "\r"):
        return None
    close = re.compile(r"(?m)^[ \t]*" + re.escape(quote) + "@")
    match = close.search(text, index + 3)
    end = match.start() if match else len(text)
    if quote == '"':
        position = index + 3
        while position < end:
            if text[position] == "`":
                position += 2
            elif text.startswith("$(", position):
                position = _ps_subexpression(text, position + 1, bodies, depth)
            else:
                position += 1
    return match.end() if match else len(text)


def _ps_statements(text: str, depth: int = 0) -> list:
    """Split PowerShell text into statements of words, recursing into `$(...)` bodies."""
    statements: list[list[str]] = []
    words: list[str] = []
    word: str | None = None
    bodies: list[str] = []
    index, length = 0, len(text)

    def end_word():
        nonlocal word
        if word is not None:
            words.append(word)
            word = None

    def end_statement():
        nonlocal words
        end_word()
        if words:
            statements.append(words)
        words = []

    while index < length:
        char = text[index]
        if char == "`":
            # The escape character; at a line end it continues the line.
            following = text[index + 1 : index + 2]
            if following not in ("\n", "\r", ""):
                word = (word or "") + following
            index += 2
        elif char == "<" and text.startswith("<#", index):
            close = text.find("#>", index + 2)
            index = length if close < 0 else close + 2
        elif char == "#" and word is None:
            close = text.find("\n", index)
            index = length if close < 0 else close
        elif char == "@" and word is None and text[index + 1 : index + 2] in ('"', "'"):
            skipped = _ps_here_string(text, index, bodies, depth)
            if skipped is None:
                content, index = _ps_quoted(text, index + 1, bodies, depth)
                word = _PS_QUOTED + content
            else:
                word, index = _PS_QUOTED, skipped
        elif char in "'\"":
            content, index = _ps_quoted(text, index, bodies, depth)
            # A word that opens with a quote is an expression, not a command name,
            # unless `&` runs it; mark it so the caller can tell.
            word = (word if word is not None else _PS_QUOTED) + content
        elif char in ("$", "@") and text.startswith("(", index + 1):
            index = _ps_subexpression(text, index + 1, bodies, depth)
            word = (word or "") + "$"
        elif (
            word is None
            and text.startswith("--%", index)
            and text[index + 3 : index + 4] in _PS_WORD_END
        ):
            # The stop-parsing token: PowerShell drops it and hands the rest of the line,
            # up to a newline or `|`, to the command as literal text (`;` does not end it).
            end = min(
                (
                    found
                    for found in (text.find(stop, index + 3) for stop in "\n\r|")
                    if found >= 0
                ),
                default=length,
            )
            words.extend(
                part.replace('"', "") for part in text[index + 3 : end].split()
            )
            index = end
        elif char in _PS_SEPARATORS or char == "\r":
            end_statement()
            index += 1
        elif char == "&":
            # `&&`/`||` chain pipelines; a single `&` is the call operator at the start of
            # a statement (`& sf ...`) and a background job at its end.
            if text.startswith("&&", index) or not words and word is None:
                if text.startswith("&&", index):
                    end_statement()
                    index += 2
                else:
                    words.append("&")
                    index += 1
            else:
                end_statement()
                index += 1
        elif char in " \t":
            end_word()
            index += 1
        else:
            word = (word or "") + char
            index += 1
    end_statement()
    for body in bodies:
        statements.extend(_ps_statements(body, depth + 1))
    return statements


def powershell_sf_commands(command: str) -> list:
    """Normalized argv of each literal CLI call a PowerShell command would run.

    Best-effort counterpart of `executed_sf_commands` for the PowerShell tool. A statement
    starts after `;`, `|`, `&&`, `||`, a newline, `(`, `)`, `{` or `}`, so calls inside a
    script block (`ForEach-Object { sf ... }`) or a `$(...)`/`@(...)` subexpression count,
    and the call operator `&` or dot-sourcing `.` before the CLI name is skipped. The name
    may be quoted or a path (`& "C:\\...\\sf.cmd"`). The stop-parsing token `--%` is dropped
    and the rest of its line, up to a newline or `|`, is read as plain words, because the
    CLI still receives them. Single-quoted strings, double-quoted text outside `$(...)`,
    here-string bodies, `#` and `<# #>` comments and backtick-escaped characters (a
    `` `$( `` too) are data. Not followed (no match): `Invoke-Expression`/`iex`,
    `Start-Process`, `powershell -Command`/`pwsh -c`, a command name held in a variable,
    sub-commands held in a variable or splatted (`sf @args`), and aliases or functions
    that wrap the CLI.
    """
    if not isinstance(command, str):
        return []
    found: list = []
    for words in _ps_statements(command):
        invoked = False
        while words:
            assignment = _PS_ASSIGNMENT.fullmatch(words[0])
            if words[0] in _PS_CALL_OPERATORS:
                words, invoked = words[1:], True
            elif assignment and assignment.group(1):
                words = [assignment.group(1), *words[1:]]   # `$r=sf ...`
            elif assignment and len(words) > 1 and _PS_ASSIGNMENT_OPERATOR.fullmatch(words[1]):
                words = words[2:]                           # `$r = sf ...`
            elif assignment and words[0].endswith('='):
                words = words[1:]                           # `$r= sf ...`
            else:
                break
        if words and words[0].startswith(_PS_QUOTED) and not invoked:
            continue  # `"sf"` alone is a string value; only `& "sf"` runs it
        call, _ = _sf_call([word.replace(_PS_QUOTED, '') for word in words])
        if call is not None and call.argv not in found:
            found.append(call.argv)
    return found


def mutation_verb(argv: list) -> str | None:
    """Classify a normalized argv: deploy-start, deploy-quick, deploy-other, delete or None."""
    if argv[1:3] == ["project", "deploy"]:
        sub = argv[3] if len(argv) > 3 else ""
        if sub.startswith("-"):
            return "deploy-start"
        return {"start": "deploy-start", "quick": "deploy-quick"}.get(
            sub, "deploy-other"
        )
    if argv[1:3] == ["project", "delete"]:
        return "delete"
    return None


def target_orgs(argv: list) -> tuple:
    """Return (distinct literal target orgs in order, ambiguous) for one call."""
    targets, ambiguous = [], False
    index = 1
    while index < len(argv):
        token, value = argv[index], None
        if token in _TARGET_FLAGS or token in ("-o", "-u"):
            if index + 1 < len(argv) and not argv[index + 1].startswith("-"):
                value = argv[index + 1]
                index += 1
            else:
                ambiguous = True
        elif any(token.startswith(flag + "=") for flag in _TARGET_FLAGS):
            value = token.split("=", 1)[1]
        elif token[:2] in ("-o", "-u") and not token.startswith("--"):
            value = token[3:] if token[2:3] == "=" else token[2:]
        if value is not None:
            if value.strip() and _LITERAL_ORG.fullmatch(value):
                targets.append(value)
            else:
                ambiguous = True
        index += 1
    return list(dict.fromkeys(targets)), ambiguous


def inline_prod_confirmation(call: SfCall) -> bool:
    """The Claude override marker, honored only on the call itself.

    A leading ``CONFIRM_PROD=1`` assignment of this call, or a
    ``--I-CONFIRM-PROD`` argument before any comment word.
    """
    if 'CONFIRM_PROD=1' in call.prefix:
        return True
    for token in call.argv[1:]:
        if token.startswith('#'):
            return False
        if token == '--I-CONFIRM-PROD':
            return True
    return False


def mutation_hint(text: str) -> bool:
    return bool(SF_MUTATION_HINT.search(text))


def mutation_context_is_ambiguous(command: str) -> bool:
    """Refuse context changes that the event cwd/environment cannot describe."""
    scan = scan_sf(command)
    if scan.unparsed:
        return True
    for argv in scan.segments:
        if any('$' in token or '`' in token or
               (_ASSIGNMENT.match(token) and token != 'CONFIRM_PROD=1')
               for token in argv):
            return True
        for index, token in enumerate(argv):
            name = _command_name(token)
            if name == 'exec' and index + 1 < len(argv) and argv[index + 1].startswith('-'):
                return True
            if token == 'CONFIRM_PROD=1':
                continue
            if name in {'!', '{', 'command', 'builtin', 'exec', 'if', 'elif', 'then',
                        'else', 'do', 'while', 'until'} or token.startswith('-'):
                continue
            if (name in {'cd', 'pushd', 'popd', 'export', 'unset', 'source', '.',
                         'env', 'sudo', 'nice', 'setsid', 'nohup', 'time'}
                    or _ASSIGNMENT.match(token)):
                return True
            break
    return any(argv[1:3] in (['config', 'set'], ['config', 'unset'])
               for argv in literal_sf_commands(command))
