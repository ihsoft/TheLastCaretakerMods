"""Control flow for Kismet statements. A saved continuation belongs to one VM state."""

from collections import defaultdict, deque

from tools import asset_kismet


BRANCHES = {"EX_JumpIfNot", "EX_PopExecutionFlowIfNot"}
SEQUENTIAL = asset_kismet.FALLTHROUGH | asset_kismet.EVENTS.keys() | {"EX_LetValueOnPersistentFrame"}


def resume_sites(script, function):
    """Identify explicit latent callbacks to this event graph on self."""
    sites = defaultdict(list)
    for node in script:
        for expr in asset_kismet._expressions(node):
            if (expr["Token"] != "EX_StructConst" or
                    expr.get("Struct") != {"ObjectName": "Class'LatentActionInfo'", "ObjectPath": "/Script/Engine"}):
                continue
            props = expr.get("Properties") or []
            if (len(props) == 4 and props[0].get("Token") == "EX_SkipOffsetConst"
                    and type(props[0].get("Value")) is int and props[2].get("Token") == "EX_NameConst"
                    and props[2].get("Value") == function and props[3].get("Token") == "EX_Self"):
                sites[props[0]["Value"]].append(node.get("StatementIndex"))
    return dict(sites)


class Flow:
    """Keep stack contexts separate until projecting results onto statement offsets."""

    def __init__(self, instructions, entry=None, *, event=False):
        self.code = instructions
        self.index = {pc: i for i, (pc, _, _) in enumerate(instructions)}
        self.gaps = set()
        self.states = defaultdict(list)
        self.before = defaultdict(list)
        self.after = defaultdict(list)
        self.facts = None
        if not instructions:
            self.gaps.add("empty")
            return
        if None in self.index or len(self.index) != len(instructions):
            self.gaps.add("invalid-offsets")
            return
        if event and entry is None:
            self.gaps.add("missing-entry")
            return
        stack = ()
        if entry is not None:
            if entry not in self.index:
                self.gaps.add("invalid-entry")
                return
            for pc, token, arg in instructions:
                if token == "EX_PushExecutionFlow":
                    stack += ((pc, arg),)
                elif token == "EX_ComputedJump" and arg == "EntryPoint":
                    break
                else:
                    self.gaps.add("unknown-dispatch")
                    return
            else:
                self.gaps.add("missing-dispatch")
                return
        self.root = (instructions[0][0] if entry is None else entry, stack)
        pending = deque([self.root])
        seen = {self.root}
        while pending:
            state = pending.popleft()
            self.states[state[0]].append(state)
            for pc, stack, outcome in self._successors(*state):
                if pc not in self.index:
                    self.gaps.add("invalid-transfer")
                    continue
                dest = (pc, stack)
                if dest not in seen:
                    if len(seen) >= 20000:
                        self.gaps.add("state-limit")
                        continue
                    pending.append(dest)
                    seen.add(dest)
                self.after[state].append((dest, outcome))
                self.before[dest].append(state)

    def _successors(self, pc, stack):
        i = self.index[pc]
        _, token, arg = self.code[i]
        conditional = token in BRANCHES
        if token in ("EX_Return", "EX_EndOfScript"):
            return
        if token in ("EX_Jump", "EX_JumpIfNot"):
            yield arg, stack, False if conditional else None
            if not conditional:
                return
        elif token == "EX_PushExecutionFlow":
            # Distinct instructions may save the same return address.
            if (pc, arg) in stack:
                self.gaps.add("repeated-push")
                return
            stack += ((pc, arg),)
        elif token in ("EX_PopExecutionFlow", "EX_PopExecutionFlowIfNot"):
            if not stack:
                self.gaps.add("empty-stack")
            else:
                yield stack[-1][1], stack[:-1], False if conditional else None
            if not conditional:
                return
        elif token not in SEQUENTIAL:
            self.gaps.add(token)
            return
        if i + 1 < len(self.code):
            yield self.code[i+1][0], stack, True if conditional else None

    def successors(self, pc):
        edges = []
        for state in self.states.get(pc, ()):
            for dest, outcome in self.after[state]:
                edge = dict(statement=dest[0])
                if outcome is not None:
                    edge["when"] = outcome
                if edge not in edges:
                    edges.append(edge)
        return edges

    def _required(self):
        # A branch outcome is necessary only if every path has traversed
        # that edge. Intersect at joins and revisit loops when facts shrink.
        facts = {self.root: frozenset()}
        pending = deque([self.root])
        while pending:
            state = pending.popleft()
            for dest, outcome in self.after[state]:
                incoming = facts[state]
                if outcome is not None:
                    incoming = incoming.union(((state[0], outcome),))
                if dest in facts:
                    incoming = facts[dest].intersection(incoming)
                    if incoming == facts[dest]:
                        continue
                facts[dest] = incoming
                pending.append(dest)
        return facts

    def required(self, pc):
        if self.facts is None:
            self.facts = self._required()
        return sorted(frozenset.intersection(*(self.facts[s] for s in self.states[pc])))

    def reaching(self, pc, classify, allow=None):
        """Walk each predecessor path to its first definition or uncertainty."""
        writes, stops, seen = set(), set(), set()
        pending = list(self.states.get(pc, ()))
        while pending:
            state = pending.pop()
            if state == self.root:
                stops.add("no-definition")
            for prev in self.before[state]:
                if prev in seen:
                    continue
                if allow and not any(dest == state and allow(prev[0], outcome)
                                     for dest, outcome in self.after[prev]):
                    continue
                seen.add(prev)
                i = self.index[prev[0]]
                kind = classify(i)
                if kind == "write":
                    writes.add(i)
                elif kind:
                    stops.add(kind)
                else:
                    pending.append(prev)
        return sorted(writes), sorted(stops)
