# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""The Admin tab's CLI view: run the prototype's own command-line tools from the browser.

Safe by construction:
  - no shell: the line is split into arguments (shlex) and run as `python <script> args`;
  - only the prototype's scripts, each with an allowlist of options and subcommands (no path options, no servers);
  - decisions are recorded as the person using the UI (--user / --reviewer are filled in, never someone else);
  - only admin and knowledge-ops users may use it (checked by api.py).
"""
import os
import shlex

HERE = os.path.dirname(os.path.abspath(__file__))
PROTO = os.path.dirname(HERE)

V = "value"            # option takes a value
F = "flag"             # option is a switch
AGENT_FLAGS = {"--dry-run": F, "--review": F, "--resolve": V, "--decision": V, "--reviewer": V, "--verify-audit": F}

# name -> (folder relative to Prototype, script, options, allowed first positionals (None = any/none), max positionals, slow)
COMMANDS = {
    "prototype": (".", "run_prototype.py", {"--fresh": F, "--test": F, "--status": F, "--search": V, "--audience": V, "--doc": V,
                                            "--queue": F, "--user": V, "--ask": V, "--channel": V, "--reset-sources": F, "--empty": F}, None, 0),
    "pipeline": ("Agents", "run_pipeline.py", {"--fresh": F, "--status": F, "--test": F, "--backfill": F}, None, 0),
    "storage": ("Storage Layer", "storage.py", {"--role": V, "--producer": V, "--audience": V, "--limit": V, "--top": V},
                ["status", "doc", "search", "tasks", "events", "graph", "audit", "registry", "metrics"], 2),
    "governance": ("Governance", "governance_agent.py", {"--role": V, "--user": V, "--gate": V, "--decision": V, "--reason-code": V,
                                                         "--comment": V, "--reauth": F, "--dry-run": F},
                   ["run", "queue", "show", "decide", "dashboard", "verify-audit"], 2),
    "answers": ("Answer Engine", "answer_engine.py", {"--channel": V}, ["ask", "evaluate"], 2),
    "ingest": ("Agents/Ingest Agent", "ingest_agent.py", {"--mode": V, "--source": V, "--item": V, "--dry-run": F, "--verify-audit": F}, None, 0),
    "phi": ("Agents/PHI scan and scrub Agent", "phi_agent.py", AGENT_FLAGS, None, 0),
    "language": ("Agents/Language Agent", "language_agent.py", AGENT_FLAGS, None, 0),
    "dedupe": ("Agents/Remove Duplicates Agent", "dedupe_agent.py", AGENT_FLAGS, None, 0),
    "classify": ("Agents/Classify and tag Agent", "classify_agent.py", AGENT_FLAGS, None, 0),
    "readiness": ("Agents/Redainess checks Agent", "readiness_agent.py", AGENT_FLAGS, None, 0),
    "index": ("Agents/Embed and index agent", "index_agent.py",
              dict(AGENT_FLAGS, **{"--search": V, "--top": V, "--audience": V, "--promote": F}), None, 0),
}
SCRIPT_ALIASES = {spec[1]: name for name, spec in COMMANDS.items()}
BLOCKED = {"--ui": "the web UI is already running", "--api": "start servers from a terminal, not from the web UI",
           "--port": "start servers from a terminal, not from the web UI", "reset": "use Admin › Pipeline › Rebuild from scratch",
           "--data": "path options are not available here", "--storage": "path options are not available here",
           "--workspace": "path options are not available here", "--data-sources": "path options are not available here",
           "--no-storage": "not available here"}
READ_ONLY_HINTS = {"--status", "--review", "--search", "--doc", "--ask", "--verify-audit", "--queue"}

HELP = """Prototype CLI: the same tools as a terminal, run from the Prototype folder. No shell: one command per line.

  prototype --status | --search "question" [--audience member] | --doc "ServiceNow:KB0010101"
  prototype --ask "Is mail order shipping free?" [--channel sms] | --queue [--user U-KR1] | --test | --fresh
  pipeline [--status] [--fresh] [--test]           run the agents in order (or show the task queue)
  storage status | doc ITEM | search "q" | tasks | events | graph | audit | registry | metrics
  governance queue [--role legal] | show CASE_ID | dashboard | verify-audit | run
  governance decide CASE_ID --gate knowledge_reviewer --decision approve      (recorded as you)
  answers ask "question" [--channel ivr] | answers evaluate
  ingest|phi|language|dedupe|classify|readiness|index  [--review] [--verify-audit] [--dry-run]
  index --search "question" [--audience member] | index --promote
  <agent> --resolve SUBJECT --decision DECISION                              (recorded as you)

You can also type the script names (python3 run_prototype.py --status, storage.py status, ...).
Keys: ↑/↓ history · Ctrl+L clear · Tab completes a command name."""


class CLIError(Exception):
    pass


def parse(line, acting_user):
    """Return (display, cwd, argv, slow, writes) for an allowed command line, or raise CLIError."""
    try:
        toks = shlex.split(line.strip())
    except ValueError as e:
        raise CLIError(f"could not read the command: {e}") from None
    if not toks:
        raise CLIError("type a command, or `help`")
    if toks[0] in ("python", "python3", "py") or toks[0].endswith(("python.exe", "python3")):
        toks = toks[1:]
        if toks and toks[0] == "-3":
            toks = toks[1:]
    if not toks:
        raise CLIError("which script? Type `help`")
    name = toks[0].replace("\\", "/").split("/")[-1]
    name = SCRIPT_ALIASES.get(name, name)
    if name not in COMMANDS:
        raise CLIError(f"unknown command `{toks[0]}`. Only the prototype's own tools are available here; type `help`.")
    folder, script, opts, subs, max_pos = COMMANDS[name]
    args, positionals, i = [], [], 1
    while i < len(toks):
        t = toks[i]
        key = t.split("=", 1)[0]
        if key in BLOCKED or t in BLOCKED:
            raise CLIError(f"`{key}` is not available in the web CLI: {BLOCKED.get(key) or BLOCKED[t]}")
        if t.startswith("-"):
            if key not in opts:
                raise CLIError(f"`{key}` is not an option of {name}. Allowed: {', '.join(sorted(opts)) or 'none'}")
            if opts[key] == V:
                if "=" in t:
                    args.append(t)
                else:
                    if i + 1 >= len(toks):
                        raise CLIError(f"`{key}` needs a value")
                    args += [key, toks[i + 1]]
                    i += 1
            else:
                if "=" in t:
                    raise CLIError(f"`{key}` is a switch and takes no value")
                args.append(key)
        else:
            if len(positionals) >= max_pos:
                raise CLIError(f"unexpected `{t}` for {name}; type `help`")
            if not positionals and subs is not None and t not in subs:
                raise CLIError(f"{name} commands: {', '.join(subs)}")
            positionals.append(t)
            args.append(t)
        i += 1
    flags = {a.split("=", 1)[0] for a in args if a.startswith("--")}
    # decisions are always recorded as the person using the UI
    if name == "governance" and positionals[:1] == ["decide"]:
        args = _as_me(args, "--user", acting_user)
    if "--resolve" in flags:
        args = _as_me(args, "--reviewer", acting_user)
    writes = bool(flags & {"--fresh", "--resolve", "--promote", "--reset-sources", "--backfill"}) or positionals[:1] in (["decide"], ["run"]) \
        or (name in ("pipeline", "ingest", "phi", "language", "dedupe", "classify", "readiness", "index") and not flags & READ_ONLY_HINTS
            and "--dry-run" not in flags)
    slow = "--test" in flags or "--fresh" in flags
    display = " ".join(["python3", script] + [shlex.quote(a) for a in args])
    return display, os.path.join(PROTO, *folder.split("/")), [script] + args, slow, writes


def _as_me(args, opt, me):
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a == opt or a.startswith(opt + "="):
            val = a.split("=", 1)[1] if "=" in a else (args[i + 1] if i + 1 < len(args) else "")
            if val != me:
                raise CLIError(f"{opt} must be you ({me}): decisions in the web CLI are recorded as the person using it")
            i += 1 if "=" in a else 2
            continue
        out.append(a)
        i += 1
    return out + [opt, me]
