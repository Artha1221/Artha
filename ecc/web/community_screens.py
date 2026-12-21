"""Transparent fundamental screens over one published screener snapshot."""
import json
import math
import operator
import os
import re
import secrets
import unicodedata
from datetime import datetime, timezone

import research_data
import site_services


def _field(label, unit, description):
    return {'label': label, 'unit': unit, 'description': description}


FIELDS = {
    'price': _field('Price', '₹', 'Snapshot share price.'),
    'marketCapCr': _field('Market cap', '₹ Cr', 'Market value of equity in crore.'),
    'pe': _field('P/E', 'x', 'Price relative to earnings per share.'),
    'fwdPe': _field('Forward P/E', 'x', 'Price relative to forecast earnings per share.'),
    'pb': _field('P/B', 'x', 'Price relative to book value per share.'),
    'roe': _field('ROE', '%', 'Return on equity.'),
    'roce': _field('ROCE', '%', 'Return on capital employed.'),
    'opm': _field('Operating margin', '%', 'Operating profit as a share of revenue.'),
    'netMargin': _field('Net margin', '%', 'Net profit as a share of revenue.'),
    'de': _field('Debt/equity', 'x', 'Debt relative to equity.'),
    'cfoPat': _field('CFO/PAT', 'x', 'Operating cash flow relative to profit after tax.'),
    'revGrowth': _field('Revenue growth', '%', 'Year-on-year revenue change.'),
    'patGrowth': _field('PAT growth', '%', 'Year-on-year change in profit after tax.'),
    'revCagr3Y': _field('3Y revenue CAGR', '%', 'Compound annual revenue growth over three years.'),
    'promoterPct': _field('Promoter holding', '%', 'Share of equity held by promoters.'),
    'fcfCr': _field('Free cash flow', '₹ Cr', 'Free cash flow in crore.'),
    'pctFrom52wHigh': _field('From 52-week high', '%', 'Price change from the 52-week high.'),
    'chg1d': _field('1D change', '%', 'One-day price change.'),
    'chg1y': _field('1Y change', '%', 'One-year price change.'),
    'analystCount': _field('Analysts', 'count', 'Number of analysts covering the company.'),
    'profScore': _field('Profitability score', '0-100', 'Snapshot profitability score.'),
    'solvScore': _field('Solvency score', '0-100', 'Snapshot solvency score.'),
    'sector': _field('Sector', 'text', 'Sector classification.'),
    'subtype': _field('Subtype', 'text', 'Company subtype code.'),
}
_TEXT = ('sector', 'subtype', 'symbol', 'name')
_TOKEN = re.compile(r"""[A-Za-z_]\w*|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|'[^'\\\r\n]*'|"[^"\\\r\n]*"|<=|>=|==|!=|[()<>+*/-]""", re.ASCII)
_PRECEDENCE = {'OR': 1, 'AND': 2, '<': 4, '<=': 4, '>': 4, '>=': 4, '==': 4, '!=': 4,
               '+': 5, '-': 5, '*': 6, '/': 6}
_OPS = {'OR': operator.or_, 'AND': operator.and_, 'NOT': operator.not_,
        '<': operator.lt, '<=': operator.le, '>': operator.gt, '>=': operator.ge,
        '==': operator.eq, '!=': operator.ne, '+': operator.add, '-': operator.sub,
        '*': operator.mul, '/': operator.truediv, 'neg': operator.neg, 'pos': operator.pos}


def _tokens(formula):
    if not isinstance(formula, str) or not 1 <= len(formula) <= 500:
        raise ValueError('Enter a formula of up to 500 characters.')
    tokens = []
    pos = 0
    while pos < len(formula):
        if formula[pos].isspace():
            pos += 1
            continue
        match = _TOKEN.match(formula, pos)
        if not match:
            raise ValueError(f'Invalid formula token at character {pos + 1}.')
        token = match.group()
        tokens.append(token.upper() if token.upper() in ('AND', 'OR', 'NOT') else token)
        pos = match.end()
    return tokens


class _Parser:
    """Precedence climbing. Each expression returns its type, tree and height."""
    def __init__(self, formula):
        self.tokens = _tokens(formula)
        self.index = self.nodes = 0
        self.fields = []

    def peek(self):
        return self.tokens[self.index] if self.index < len(self.tokens) else ''

    def node(self, kind, tree, height=1):
        self.nodes += 1
        if self.nodes > 60 or height > 12:
            raise ValueError('Formula exceeds 60 nodes or depth 12.')
        return kind, tree, height

    def expression(self, minimum=1, nesting=0):
        if nesting > 12:
            raise ValueError('Formula exceeds depth 12.')
        token = self.peek()
        self.index += 1
        if token == '(':
            kind, tree, height = self.expression(1, nesting + 1)
            if self.peek() != ')':
                raise ValueError('Expected closing parenthesis.')
            self.index += 1
        elif token in ('NOT', '+', '-'):
            kind, child, height = self.expression(3 if token == 'NOT' else 7, nesting + 1)
            if kind != ('bool' if token == 'NOT' else 'number'):
                raise ValueError(f'Invalid operand for {token}.')
            op = {'-': 'neg', '+': 'pos', 'NOT': 'NOT'}[token]
            kind, tree, height = self.node(kind, (op, child), height + 1)
        elif token in FIELDS:
            if token not in self.fields:
                self.fields.append(token)
            kind, tree, height = self.node('text' if token in _TEXT else 'number', ('field', token))
        elif token.startswith(("'", '"')):
            kind, tree, height = self.node('text', ('literal', token[1:-1]))
        elif token and (token[0].isdigit() or token[0] == '.'):
            number = float(token)
            if not math.isfinite(number):
                raise ValueError('Numbers must be finite.')
            kind, tree, height = self.node('number', ('literal', number))
        elif token.isidentifier():
            raise ValueError(f'Unknown or prohibited screen field: {token}.')
        else:
            raise ValueError('Expected a field, number or comparison.')

        while (precedence := _PRECEDENCE.get(self.peek(), 0)) >= minimum:
            op = self.peek()
            self.index += 1
            other, right, depth = self.expression(precedence + 1, nesting)
            if kind != other:
                raise ValueError(f'Mismatched types for {op}.')
            if op in ('AND', 'OR'):
                if kind != 'bool':
                    raise ValueError(f'{op} requires comparisons.')
            elif precedence == 4:
                if kind == 'bool' or (kind == 'text' and
                        (op not in ('==', '!=') or 'field' not in (tree[0], right[0]))):
                    raise ValueError('Use numeric comparisons or == and != with sector or subtype.')
                kind = 'bool'
            elif kind != 'number':
                raise ValueError('Arithmetic requires numeric operands.')
            kind, tree, height = self.node(kind, (op, tree, right), max(height, depth) + 1)
        return kind, tree, height

    def parse(self):
        kind, tree, _ = self.expression()
        if self.peek() or kind != 'bool' or not self.fields:
            raise ValueError('Use a complete comparison involving a screen field.')
        formula = ' '.join(self.tokens)
        if len(formula) > 500:
            # Keep long definitions replayable without changing spaces inside literals.
            formula = self.tokens[0]
            for left, right in zip(self.tokens, self.tokens[1:]):
                formula += (' ' if left.isidentifier() and right.isidentifier() else '') + right
        return formula, tree


def _validate(definition):
    if not isinstance(definition, dict):
        raise ValueError('Expected a screen definition.')
    parser = _Parser(definition.get('formula'))
    formula, tree = parser.parse()
    sort = definition.get('sort', 'symbol')
    direction = definition.get('dir', 'asc')
    coverage = definition.get('coverage', 'all')
    if not isinstance(sort, str) or (sort not in FIELDS and sort not in ('symbol', 'name')):
        raise ValueError('Unsupported sort field.')
    if direction not in ('asc', 'desc') or coverage not in ('all', 'full', 'core'):
        raise ValueError('Invalid direction or coverage.')
    if definition.get('missingPolicy', 'exclude') != 'exclude':
        raise ValueError('Only the exclude missing policy is supported.')
    return {'formula': formula, 'sort': sort, 'dir': direction, 'coverage': coverage,
            'missingPolicy': 'exclude'}, tree, parser.fields


def _calculate(tree, row):
    op = tree[0]
    if op == 'field':
        return row[tree[1]]
    if op == 'literal':
        return tree[1]
    # Evaluate both sides even for OR, so a missing metric cannot be masked.
    result = _OPS[op](*(_calculate(child, row) for child in tree[1:]))
    if not math.isfinite(result):
        raise ArithmeticError
    return result


def _present(key, value):
    if key in _TEXT:
        return isinstance(value, str) and bool(value.strip())
    return type(value) in (int, float) and math.isfinite(value)


def evaluate_screen(definition, snapshot=None):
    clean, tree, keys = _validate(definition)
    snap = research_data._screener_snapshot() if snapshot is None else snapshot
    rows = snap['rows']
    matched = []
    excluded = 0
    for row in rows:
        if clean['coverage'] != 'all' and bool(row.get('coverage')) != (clean['coverage'] == 'full'):
            continue
        if not all(_present(key, row.get(key)) for key in keys):
            excluded += 1
            continue
        try:
            if _calculate(tree, row):
                matched.append({k: v if _present(k, v) else None for k, v in row.items()
                                if k in FIELDS or k in ('symbol', 'name')})
        except ArithmeticError:
            excluded += 1

    sort = clean['sort']
    matched.sort(key=lambda r: r['symbol'])
    present = [r for r in matched if r.get(sort) is not None]
    missing = [r for r in matched if r.get(sort) is None]
    present.sort(key=lambda r: r[sort], reverse=clean['dir'] == 'desc')
    return {
        **clean, 'fields': [{'key': k, 'label': FIELDS[k]['label'], 'unit': FIELDS[k]['unit']} for k in keys],
        'snapshotDate': snap.get('updatedAt', snap.get('snapshotDate', '')),
        'totalRows': len(rows), 'excludedMissingCount': excluded, 'matchedCount': len(matched),
        'rows': present + missing,
        'framing': 'Matches reflect the stated rules and snapshot only. For research, not investment advice.',
    }


def community_publishing_enabled():
    return os.environ.get('ARTHA_COMMUNITY_SCREENS_PUBLIC') == 'true'


_BANNED = re.compile(
    r'\b(?:buy|sell|recommend(?:ed|ations?)?|signals?|targets?|guaranteed?|assured|commissions?|'
    r'brokers?|brokerage|execution|profit\s+leaderboards?|trade\s+now|place\s+orders?)\b'
    r'|://|www\.|<\s*/?[a-z][^>]*>', re.I)


def _text(value, limit, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f'Expected text up to {limit} characters.')
    value = unicodedata.normalize('NFKC', value.strip())
    if len(value) > limit or _BANNED.search(value.replace('_', ' ')):
        raise ValueError('Use plain research language without advice, promotions or execution links.')
    return value


def _now():
    return datetime.now(timezone.utc).isoformat()


def _load(screen_id):
    if not isinstance(screen_id, str) or not re.fullmatch('[0-9a-f]{32}', screen_id):
        raise KeyError('Screen not found.')
    raw, hidden = site_services.redis(['GET', 'screen:' + screen_id], ['GET', 'screen_hidden:' + screen_id])
    if not raw:
        raise KeyError('Screen not found.')
    return json.loads(raw), bool(hidden)


def _resolve(uid, screen_id, version=None):
    record, hidden = _load(screen_id)
    versions = record['versions']
    if version is None:
        version = len(versions)
    if type(version) is not int or not 1 <= version <= len(versions):
        raise KeyError('Screen version not found.')
    selected = versions[version - 1]
    # A private edit revokes every public permalink. Publishing never reveals private drafts.
    if uid != record['owner'] and (hidden or not community_publishing_enabled()
                                  or versions[-1]['visibility'] != 'public' or selected['visibility'] != 'public'):
        raise KeyError('Screen not found.')
    return record, selected, hidden


def get_screen(uid, screen_id, version=None):
    record, selected, hidden = _resolve(uid, screen_id, version)
    comments = site_services.redis(['LRANGE', 'screen_comments:' + screen_id, 0, -1])[0]
    result = {'id': screen_id, **selected, 'hidden': hidden,
              'comments': [c for c in map(json.loads, comments) if c['version'] == selected['version']]}
    if uid == record['owner']:
        result['versions'] = record['versions']
    source = record.get('forkedFrom')
    if source:
        try:
            _resolve(uid, source['screenId'], source['version'])
        except KeyError:
            pass  # A public fork must not disclose a private source title or id.
        else:
            result['forkedFrom'] = source
    return result


def list_screens(uid):
    ids = sorted(site_services.redis(['SMEMBERS', 'screens:' + uid])[0])
    if not ids:
        return []
    records = site_services.redis(*(['GET', 'screen:' + sid] for sid in ids))
    screens = []
    for sid, raw in zip(ids, records):
        if raw:
            record = json.loads(raw)
            if record['owner'] == uid:
                screens.append({'id': sid, **record['versions'][-1]})
    return screens


def save_screen(uid, data, *, source=None):
    if not uid:
        raise PermissionError('Sign in to save screens.')
    if not isinstance(data, dict):
        raise ValueError('Expected a screen.')
    if 'definition' in data:
        if not isinstance(data['definition'], dict):
            raise ValueError('Expected a screen definition.')
        data = {**data['definition'], **data}
    screen_id = data.get('id')
    if screen_id is None:
        screen_id = secrets.token_hex(16)
        record = {'owner': uid, 'versions': []}
        if source:
            record['forkedFrom'] = source
    else:
        record, _ = _load(screen_id)
        if record['owner'] != uid:
            raise KeyError('Screen not found.')
    versions = record['versions']
    previous = versions[-1] if versions else {}
    visibility = data.get('visibility', previous.get('visibility', 'private'))
    if visibility not in ('public', 'private'):
        raise ValueError('Invalid visibility.')
    if visibility == 'public' and not community_publishing_enabled():
        raise ValueError('Community publishing is disabled.')
    clean, _, _ = _validate({**previous, **data})
    notes = previous.get('notes', '') if previous.get('visibility') == visibility else ''
    versions.append({
        **clean, 'version': len(versions) + 1, 'visibility': visibility, 'createdAt': _now(),
        'title': _text(data.get('title', previous.get('title')), 120),
        'notes': _text(data.get('notes', notes), 2000, required=False),
    })
    site_services.redis(['SET', 'screen:' + screen_id, json.dumps(record)], ['SADD', 'screens:' + uid, screen_id])
    return get_screen(uid, screen_id)


def fork_screen(uid, screen_id, version=None, title=None):
    _, selected, _ = _resolve(uid, screen_id, version)
    source = {'screenId': screen_id, 'version': selected['version'], 'title': selected['title']}
    return save_screen(uid, {**selected, 'title': selected['title'] if title is None else title,
                             'visibility': 'private'}, source=source)


def add_comment(uid, screen_id, text, version=None):
    if not uid:
        raise PermissionError('Sign in to comment.')
    _, selected, _ = _resolve(uid, screen_id, version)
    comment = {'version': selected['version'], 'text': _text(text, 1000), 'createdAt': _now()}
    site_services.redis(['LPUSH', 'screen_comments:' + screen_id, json.dumps(comment)])
    return comment


def report_screen(uid, screen_id, reason, version=None):
    if not uid:
        raise PermissionError('Sign in to report.')
    _, selected, _ = _resolve(uid, screen_id, version)
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 1000:
        raise ValueError('Enter a report reason up to 1000 characters.')
    report = {'screenId': screen_id, 'version': selected['version'], 'reporter': uid,
              'reason': reason.strip(), 'createdAt': _now()}
    site_services.redis(['LPUSH', 'screen_reports', json.dumps(report)])


def moderate_screen(uid, screen_id):
    # The editable profile role lives in identity:<uid>, separate from the account record.
    if not uid or (site_services.get_user(uid) or {}).get('role') not in ('admin', 'moderator'):
        raise PermissionError('Moderator access required.')
    _load(screen_id)
    site_services.redis(['SET', 'screen_hidden:' + screen_id, '1'])


def erase_screens(uid):
    # Email account ids can be reused after deletion.
    key = 'screens:' + uid
    ids = site_services.redis(['SMEMBERS', key])[0]
    site_services.redis(['DEL', key, *(prefix + sid for sid in ids
                                       for prefix in ('screen:', 'screen_hidden:', 'screen_comments:'))])
