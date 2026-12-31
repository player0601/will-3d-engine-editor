
import wr_domtype


DEFAULT_DELAY_STEP = 1.5
FLASH_SECONDS = 0.9


def _existing_sections(text):
    used = set()
    for line in (text or "").splitlines():
        t = line.strip()
        if t.startswith("[ON_COMPLETE") and t.endswith("]"):
            body = t[1:-1]
            used.add(body[len("ON_COMPLETE"):].lstrip("_") or "0")
    return used


def _next_suffixes(used, n):
    out = []
    if "0" not in used:
        out.append("0")
    i = 1
    while len(out) < n:
        if str(i) not in used:
            out.append(str(i))
        i += 1
        if i > 512:
            break
    return out[:n]


def _section_name(suffix):
    return "ON_COMPLETE" if suffix == "0" else "ON_COMPLETE_%s" % suffix


def build_unlock_sequence(targets, cmd="UNLOCK", first_delay=0.0,
                          step=DEFAULT_DELAY_STEP, group_size=1,
                          existing=""):
    targets = [t for t in (targets or []) if t]
    if not targets:
        return (existing or "").rstrip() + "\r\n" if existing else ""
    group_size = max(1, min(9, int(group_size)))
    chunks = [targets[i:i + group_size]
              for i in range(0, len(targets), group_size)]

    used = _existing_sections(existing)
    sufs = _next_suffixes(used, len(chunks))

    body = []
    for i, (suf, chunk) in enumerate(zip(sufs, chunks)):
        delay = first_delay + step * i
        lines = ["[%s]" % _section_name(suf)]
        for j, nm in enumerate(chunk):
            key = "objName" if j == 0 else "objName_%d" % j
            lines.append('%s="%s"' % (key, nm))
        lines.append('cmd="%s"' % cmd)
        if delay:
            lines.append("delay=%g" % delay)
        body.append("\r\n".join(lines))

    text = (existing or "").rstrip()
    return (text + ("\r\n\r\n" if text else "")
            + "\r\n\r\n".join(body) + "\r\n")


def one_of_each_kind(doc):
    seen = {}
    for o in getattr(doc, "objects", []) or []:
        if not getattr(o, "is_domain", False):
            continue
        k = wr_domtype.kind_of(getattr(o, "name", ""))
        seen.setdefault(k, o)
    return [seen[k] for k in wr_domtype.KEYS if k in seen]


def parse_actions(text):
    out = []
    cur = None
    ignored = []

    def flush():
        if cur and cur["targets"]:
            out.append((cur["name"], cur["targets"],
                        cur["cmd"], cur["delay"]))

    for raw in (text or "").splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            flush()
            nm = line[1:-1].strip()
            cur = ({"name": nm, "targets": [], "cmd": "", "delay": 0.0}
                   if nm.upper().startswith("ON_COMPLETE") else None)
            continue
        if cur is None or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip().lower()
        v = v.strip().strip('"').strip()
        if k == "objname" or (k.startswith("objname_") and k[8:].isdigit()):
            cur["targets"].append(v)
        elif k == "cmd":
            cur["cmd"] = v
        elif k == "delay":
            try:
                cur["delay"] = float(v)
            except ValueError:
                pass
        elif k.startswith("delay_"):
            ignored.append((cur["name"], k))
    flush()
    out.sort(key=lambda r: r[3])
    parse_actions.ignored = ignored
    return out


parse_actions.ignored = []


def warnings_for(text):
    acts = parse_actions(text)
    out = []
    for sec, key in parse_actions.ignored:
        out.append("[%s] %s does nothing: the engine reads ONE 'delay' per "
                   "section, after the objName list. Split the targets into "
                   "separate [ON_COMPLETE_n] sections to stagger them."
                   % (sec, key))
    for sec, targets, cmd, _d in acts:
        if not cmd:
            out.append("[%s] has no cmd= , so the whole section is dropped "
                       "with an error at load." % sec)
        if len(targets) > 9:
            out.append("[%s] names %d targets; the engine reads objName plus "
                       "objName_1..objName_8, so the rest are ignored."
                       % (sec, len(targets)))
    return out


class UnlockTimeline:

    def __init__(self, script="", flash=FLASH_SECONDS):
        self.events = []
        self.flash = flash
        self.t = 0.0
        self.fired = set()
        self.active = {}
        self.load(script)

    def load(self, script):
        self.events = [(d, list(tg), cmd, sec)
                       for sec, tg, cmd, d in parse_actions(script)]
        self.reset()

    def reset(self):
        self.t = 0.0
        self.fired = set()
        self.active = {}

    @property
    def duration(self):
        if not self.events:
            return 0.0
        return max(e[0] for e in self.events) + self.flash

    def tick(self, dt):
        self.t += max(0.0, dt)
        fired_now = []
        for i, (when, targets, cmd, sec) in enumerate(self.events):
            if i in self.fired or self.t < when:
                continue
            self.fired.add(i)
            fired_now.append((sec, targets, cmd))
            for nm in targets:
                self.active[nm] = 0.0
        for nm in list(self.active):
            self.active[nm] += max(0.0, dt)
            if self.active[nm] >= self.flash:
                del self.active[nm]
        return fired_now

    def flash_for(self, name):
        a = self.active.get(name)
        if a is None:
            return 0.0
        half = self.flash / 2.0
        if half <= 0:
            return 0.0
        return (a / half) if a < half else max(0.0, (self.flash - a) / half)

    @property
    def done(self):
        return len(self.fired) >= len(self.events) and not self.active

    def schedule_lines(self):
        if not self.events:
            return ["No [ON_COMPLETE] sections -- this pickup unlocks nothing."]
        out = []
        for when, targets, cmd, sec in self.events:
            out.append("  %6.2fs  %-14s %-8s %s"
                       % (when, sec, cmd, ", ".join(targets)))
        return out
