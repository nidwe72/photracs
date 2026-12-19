"""Counting ("in = stored + listed as skipped", decision XF) and the review
list (decision UR: unmatched rows, conflicts with photracs' own data,
model-wide values that fit no single version, UF; hand edits, IA)."""
from collections import OrderedDict

# kinds of review entries
SKIPPED = 'skipped'            # the record is not imported (with the reason)
UNMATCHED = 'unmatched'        # a key or reference matches nothing (record still counted where it is stored)
CONFLICT = 'conflict'          # export value differs from photracs' own data: not overwritten
EXPORT_CONFLICT = 'export conflict'  # the exporter's own `conflicts` entries (G6)
MODEL_WIDE = 'model-wide'      # UF: a model-wide value that fits no single version
HAND_EDIT = 'hand edit'        # IA: changed since the end of track A: not overwritten
MISSING = 'missing'            # photracs has the record, the export does not
EXPORTER_SKIPPED = 'exporter skipped'  # the export's own `skipped` list
FIELD = 'field'                # a field with no phase, or a value outside its list
INFO = 'info'

KINDS = (SKIPPED, UNMATCHED, CONFLICT, HAND_EDIT, MODEL_WIDE, MISSING, FIELD, EXPORT_CONFLICT, EXPORTER_SKIPPED,
         INFO)


class Review:
    def __init__(self):
        self.counts = OrderedDict()   # (phase, part) -> {'in', 'stored', 'skipped'}
        self.items = []               # (phase, part, kind, key, text)

    def _c(self, phase, part):
        return self.counts.setdefault((phase, part), {'in': 0, 'stored': 0, 'skipped': 0})

    def stored(self, phase, part):
        c = self._c(phase, part)
        c['in'] += 1
        c['stored'] += 1

    def skip(self, phase, part, key, reason):
        c = self._c(phase, part)
        c['in'] += 1
        c['skipped'] += 1
        self.items.append((phase, part, SKIPPED, key, reason))

    def note(self, phase, part, kind, key, text):
        self.items.append((phase, part, kind, key, text))

    def balanced(self):
        """[(phase, part, counts)] where in != stored + skipped (always empty
        when every record went through stored() or skip())."""
        return [(p, f, c) for (p, f), c in self.counts.items() if c['in'] != c['stored'] + c['skipped']]

    def of(self, phase=None, kind=None):
        return [i for i in self.items if (phase is None or i[0] == phase) and (kind is None or i[2] == kind)]

    # --- output -----------------------------------------------------------

    def count_lines(self, verb='stored'):
        out = []
        for (p, f), c in self.counts.items():
            ok = 'ok' if c['in'] == c['stored'] + c['skipped'] else 'NOT BALANCED'
            out.append(f'{p:4} {f:34} in {c["in"]:5} = {verb} {c["stored"]:5} + skipped {c["skipped"]:4}  {ok}')
        return out

    def markdown(self, title, verb='stored', limit=None):
        lines = [f'# {title}', '', '## Counts (in = %s + listed as skipped)' % verb, '',
                 f'| Phase | File | In | {verb.capitalize()} | Skipped |', '|---|---|---|---|---|']
        for (p, f), c in self.counts.items():
            lines.append(f'| {p} | {f} | {c["in"]} | {c["stored"]} | {c["skipped"]} |')
        lines += ['', '## Review list', '']
        by = OrderedDict()
        for it in self.items:
            by.setdefault((it[0], it[2]), []).append(it)
        for (phase, kind), its in sorted(by.items(), key=lambda kv: (_phase_order(kv[0][0]), KINDS.index(kv[0][1]))):
            lines.append(f'### {phase} · {kind} ({len(its)})')
            lines.append('')
            shown = its if limit is None else its[:limit]
            for (_, part, _, key, text) in shown:
                lines.append(f'- `{part}` `{key}`: {text}')
            if limit is not None and len(its) > limit:
                lines.append(f'- … {len(its) - limit} more (full list: the TSV file)')
            lines.append('')
        return '\n'.join(lines)

    def tsv(self):
        rows = ['phase\tfile\tkind\tkey\ttext']
        for it in self.items:
            rows.append('\t'.join(str(x).replace('\t', ' ').replace('\n', ' ') for x in it))
        return '\n'.join(rows) + '\n'


def _phase_order(p):
    try:
        return (0, int(p[1:]))
    except (ValueError, IndexError):
        return (1, 0)
