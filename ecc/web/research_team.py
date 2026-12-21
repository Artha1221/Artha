"""Offline M7 research sessions. The human alone makes investment decisions.

Each handoff is one metric/value claim. Nova takes a separate table of sourced
facts with the same schema, never a vote among the specialists. Provider
connections and permissions belong to the caller, outside the saved record.
"""
import math
import re
import time
from abc import ABC, abstractmethod
from datetime import date, datetime
from urllib.parse import urlsplit


MAX_ROLES = 6
ROLES = dict(astra='coordinator', atlas='models', lyra='filings', vega='risk',
             orion='peers', nova='verification')
ROUTES = {topic: role for role, topic in ROLES.items() if role not in ('astra', 'nova')}
ROUTES['strategyTesting'] = 'atlas'
PROVIDERS = {name: dict(status='proposed', paid=True)
             for name in ('chatgpt', 'codex', 'claude', 'gemini', 'deepseek')}
PROVIDERS['local'] = dict(status='verified', paid=False)
STATUSES = ('proposed', 'verified', 'restricted', 'unavailable')

_SECRET_NAME = r'(?:api[_ -]?key|password|passwd|token|secret|authorization)'
_ASSIGNMENT = re.compile(
    rf'''(?i)({_SECRET_NAME}["']?\s*(?:[:=]|\bis\b)\s*)'''
    r'''(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|(?:(?:Bearer|Basic)\s+)?\S+)''')
_TOKEN = re.compile(r'(?i)(?:\bsk-|AIza)[\w.+/=-]+|Bearer\s+\S+|(?<=://)[^/\s@]+@')
_REDACTED = '[REDACTED]'


def _clean(value):
    """Copy only JSON data, scrubbing both nested fields and free text."""
    if isinstance(value, str):
        return _TOKEN.sub(_REDACTED, _ASSIGNMENT.sub(r'\1' + _REDACTED, value))
    if isinstance(value, dict):
        return {_clean(k): _REDACTED if re.search(_SECRET_NAME + '$', k, re.I) else _clean(v)
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    if value is None or type(value) in (int, bool) or isinstance(value, float) and math.isfinite(value):
        return value
    raise ValueError('Expected finite JSON data.')


_FORBIDDEN = re.compile(
    r'\b(?:buy|sell|trade|trading decisions?|recommendations?|broker(?:age)?|'
    r'(?:place|submit|execute|cancel|send|modify|placing)\b.*\borders?|order placement|'
    r'deploy\w*\b.*\bstrateg\w*|strategy deployment)\b', re.I)


def _research_only(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Research request required.')
    words = re.sub(r'([a-z])([A-Z])', r'\1 \2', text).replace('_', ' ').replace('-', ' ')
    if _FORBIDDEN.search(' '.join(words.split())):
        raise ValueError('Research only. The human alone decides.')
    return _clean(text)


def _https(url):
    if not isinstance(url, str) or re.search(r'[\s\\\x00-\x1f]', url) or _REDACTED in url:
        return False
    try:
        parts = urlsplit(url)
        return (parts.scheme == 'https' and parts.hostname and parts.username is None
                and parts.port != 0)
    except ValueError:
        return False


_REQUIRED = ('symbol', 'reportingPeriod', 'basis', 'asOfDate', 'sourceUrl',
             'companyTabUrl', 'units', 'currency', 'retrievedAt', 'metric')
_DIMENSIONS = ('reportingPeriod', 'basis', 'units', 'currency')
_IDENTITY = ('symbol', 'metric', *_DIMENSIONS, 'asOfDate')
_ISSUES = ('missingData', 'withheldComparisons', 'disagreements', 'uncertainties',
           'missingAssumptions')


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _timestamp(now):
    if now is None:
        return time.time()
    if not _number(now):
        raise ValueError('A finite timestamp is required.')
    return now


def _invalid(row):
    bad = [k for k in _REQUIRED if not isinstance(row.get(k), str) or not row[k].strip()]
    if bad:
        return bad
    if not re.fullmatch(r'[A-Z0-9&.-]+', row['symbol']):
        bad.append('symbol')
    if row['basis'] not in ('consolidated', 'standalone'):
        bad.append('basis')
    tab = re.escape('/companies/' + row['symbol'] + '#')
    if not re.fullmatch(tab + r'[\w-]+', row['companyTabUrl']):
        bad.append('companyTabUrl')
    for field in ('sourceUrl', 'nseFilingUrl'):
        if (field == 'sourceUrl' or field in row) and not _https(row[field]):
            bad.append(field)
    try:
        date.fromisoformat(row['asOfDate'])
    except ValueError:
        bad.append('asOfDate')
    try:
        stamp = datetime.fromisoformat(row['retrievedAt'].replace('Z', '+00:00'))
        if 'T' not in row['retrievedAt'] or stamp.tzinfo is None:
            bad.append('retrievedAt')
    except ValueError:
        bad.append('retrievedAt')
    if not _number(row.get('value')):
        bad.append('value')
    if row.get('kind', 'fact') not in ('fact', 'hypotheticalPnl', 'realizedTransaction'):
        bad.append('kind')
    if row['metric'].lower() in ('pnl', 'p&l') and row.get('kind', 'fact') == 'fact':
        bad.append('kind')
    if row.keys() & {'action', 'order', 'tradeDecision', 'placeOrder', 'deployStrategy', 'brokerAccount'}:
        bad.append('action')
    return bad


def _blocked(reason):
    return {**{key: [] for key in _ISSUES}, 'uncertainties': [reason],
            'verificationStatus': 'unverified', 'verifiedSummaryAllowed': False}


def _arithmetic(row, label, result):
    if 'formula' not in row:
        return
    formula = row['formula']
    if formula in ('ratio', 'percent'):
        a, b = row.get('numerator'), row.get('denominator')
        if not _number(a) or not _number(b) or not b:
            result['missingAssumptions'].append(label + ' requires numerator and nonzero denominator')
            return
        expected = a / b * (100 if formula == 'percent' else 1)
    elif formula == 'difference':
        a, b = row.get('endValue'), row.get('startValue')
        if not _number(a) or not _number(b):
            result['missingAssumptions'].append(label + ' requires startValue and endValue')
            return
        expected = a - b
    else:
        result['uncertainties'].append(label + ' unsupported formula')
        return
    if not math.isclose(row['value'], expected, rel_tol=1e-12):
        result['disagreements'].append(label + ' arithmetic mismatch')


def _fact_key(row):
    return tuple(row[k] for k in _IDENTITY) + (row.get('kind', 'fact'),)


def _verify(handoffs, references):
    result = {key: [] for key in _ISSUES}
    if not handoffs:
        result['missingData'].append('No financial handoffs')
    # Two specialists cannot cross-confirm one another via different filing links.
    sources = {row.get('sourceUrl') for row in handoffs}
    facts = {}
    for ref in references:
        if _invalid(ref) or ref['sourceUrl'] in sources or any(ref.get(k) for k in _ISSUES):
            continue
        facts.setdefault(_fact_key(ref), []).append(ref)
    for field in (*_DIMENSIONS, 'kind'):
        default = 'fact' if field == 'kind' else None
        if len({row.get(field, default) for row in handoffs}) > 1:
            result['withheldComparisons'].append(field)
    seen = {}
    for index, row in enumerate(handoffs):
        label = f"Handoff {index + 1} ({row.get('stableId', 'unknown')})"
        bad = _invalid(row)
        if bad:
            result['missingData'].extend(f'{label} {key}' for key in bad)
            continue
        for key in _ISSUES:
            if row.get(key):
                result[key].append(f'{label} {row[key]}')
        _arithmetic(row, label, result)
        key = _fact_key(row)
        if key in seen and seen[key] != row['value']:
            result['disagreements'].append(label + ' conflicts with another handoff')
        seen[key] = row['value']
        matches = facts.get(key, [])
        if len(matches) != 1:
            result['missingData'].append(label + ' needs one independent reference')
            continue
        ref = matches[0]
        if row.get('revisions', []) != ref.get('revisions', []) or row.get('restated') or ref.get('restated'):
            result['disagreements'].append(label + ' restatement requires review')
        if row['value'] != ref['value']:
            result['disagreements'].append(label + ' differs from independent reference')
    allowed = not any(result.values())
    result.update(verifiedSummaryAllowed=allowed,
                  verificationStatus='verified' if allowed else 'unverified')
    return result


def verify_handoffs(handoffs, references=(), *, nova_available=True):
    """Check a single comparison group. Missing or ambiguous evidence fails closed."""
    if nova_available is not True:
        return _blocked('Nova unavailable. Verified summary blocked.')
    try:
        return _clean(_verify(list(handoffs), references))
    except Exception:
        # A verifier failure must never reuse a previous pass or expose an exception payload.
        return _blocked('Nova error. Verified summary blocked.')


class ProviderAdapter(ABC):
    """Adapters receive detached, sanitized snapshots, never the live session."""

    @abstractmethod
    def resume(self, record):
        """Load the complete session or raise on failure."""

    @abstractmethod
    def respond(self, record, prompt):
        """Return a text response or raise on disconnection."""


class LocalAdapter(ProviderAdapter):
    """Deterministic offline session reader."""

    def resume(self, record):
        self.record = record

    def respond(self, record, prompt):
        self.resume(record)
        return (f"Tasks: {len(record['tasks'])}. Reports: {len(record['handoffs'])}. "
                f"Nova status: {record['verification']['verificationStatus']}.")


def switch_provider(session, provider_id):
    """An explicit selection is the only way to connect, including after failure."""
    entry = session.providers.get(provider_id)
    if not entry or entry['status'] != 'verified' or provider_id not in session._adapters:
        raise ValueError('Provider is not verified and connected to an adapter.')
    try:
        session._adapters[provider_id].resume(session.to_dict())
    except Exception:
        return session.disconnect()
    session.provider_id = provider_id
    return dict(providerId=provider_id, connected=True, savedWorkPreserved=True)


class ResearchSession:
    def __init__(self, *, idle_seconds=120, warning_seconds=30):
        if not (_number(idle_seconds) and _number(warning_seconds) and 0 <= warning_seconds < idle_seconds):
            raise ValueError('Warning must be shorter than the idle interval.')
        roles = {key: dict(stableId=key, name=key.title(), specialty=topic,
                           pinned=key == 'astra', status='active' if key == 'astra' else 'idle')
                 for key, topic in ROLES.items()}
        self._record = dict(roles=roles, tasks=[], transcript=[], handoffs=[], references=[],
                            idleSeconds=idle_seconds, warningSeconds=warning_seconds,
                            verification=_blocked('Nova verification pending.'))
        self.providers = _clean(PROVIDERS)
        self._adapters = {'local': LocalAdapter()}
        self.provider_id = 'local'

    def to_dict(self):
        return _clean(self._record)

    @classmethod
    def from_dict(cls, record):
        data = _clean(record)
        session = cls(idle_seconds=data['idleSeconds'], warning_seconds=data['warningSeconds'])
        roles = data['roles']
        if roles.keys() != ROLES.keys():
            raise ValueError('Expected the six fixed roles.')
        for key, default in session._record['roles'].items():
            role = roles[key]
            if any(role.get(k) != default[k] for k in ('stableId', 'pinned', 'specialty')):
                raise ValueError('Role identity is immutable.')
            if key == 'astra' and role != default:
                raise ValueError('Astra must remain pinned.')
            if role.get('mergedInto') or role['status'] == 'merged':
                target = role.get('mergedInto')
                if key == 'nova' or target not in ROUTES.values() or roles[target]['status'] == 'merged':
                    raise ValueError('Invalid specialist merge.')
        for index, task in enumerate(data['tasks'], 1):
            if task['taskId'] != index or task['stableId'] not in ROUTES.values() or task['topic'] not in ROUTES:
                raise ValueError('Invalid research task.')
            _research_only(task['prompt'])
        for row in data['handoffs']:
            if row['stableId'] not in ROLES or row['stableId'] == 'nova' or _invalid(row):
                raise ValueError('Invalid saved financial handoff.')
        session._record = data
        # A saved pass is not authority to sign a changed record.
        saved = data['verification']
        if saved['verifiedSummaryAllowed'] or saved['verificationStatus'] == 'verified':
            data['verification'] = verify_handoffs(
                data['handoffs'], data['references'], nova_available=roles['nova']['status'] in ('active', 'warning'))
        return session

    def replay_session(self):
        return self.from_dict(self.to_dict())

    def register_provider(self, provider_id, adapter, *, status, paid):
        if status not in STATUSES or type(paid) is not bool or not isinstance(adapter, ProviderAdapter):
            raise ValueError('Expected a provider adapter, permission status and paid flag.')
        if self.provider_id == provider_id:
            self.disconnect()
        self.providers[provider_id] = dict(status=status, paid=paid)
        self._adapters[provider_id] = adapter

    def disconnect(self):
        self.provider_id = None
        return dict(providerId=None, connected=False, savedWorkPreserved=True)

    def ask_provider(self, prompt):
        prompt = _research_only(prompt)
        if self.provider_id is None or self.providers[self.provider_id]['status'] != 'verified':
            return self.disconnect()
        try:
            answer = self._adapters[self.provider_id].respond(self.to_dict(), prompt)
        except Exception:
            return self.disconnect()
        return self._log('provider', providerId=self.provider_id, prompt=prompt,
                         answer=_research_only(answer))

    def _log(self, event, **fields):
        entry = _clean(dict(event=event, **fields))
        self._record['transcript'].append(entry)
        return _clean(entry)

    def _specialist(self, key):
        if key == 'astra' or key not in ROLES:
            raise ValueError('Expected one of the five fixed specialists.')
        return self._record['roles'][key]

    def spawn_specialist(self, stable_id, *, now=None):
        role = self._specialist(stable_id)
        if role['status'] == 'merged':
            raise ValueError('Specialist has been merged.')
        role.update(status='active', lastActive=_timestamp(now))
        return _clean(role)

    def rename_specialist(self, stable_id, name):
        role = self._specialist(stable_id)
        if not isinstance(name, str) or not name.strip():
            raise ValueError('A name is required.')
        role['name'] = _clean(name.strip())
        return self._log('rename', stableId=stable_id, name=role['name'])

    def check_idle(self, *, now=None):
        now = _timestamp(now)
        changes = []
        for key, role in self._record['roles'].items():
            if key == 'astra' or role['status'] not in ('active', 'warning'):
                continue
            elapsed = now - role['lastActive']
            if elapsed >= self._record['idleSeconds']:
                role['status'] = 'sleeping'
                if key == 'nova':
                    self._record['verification'] = _blocked('Nova sleeping. Verified summary blocked.')
            elif elapsed >= self._record['idleSeconds'] - self._record['warningSeconds'] and role['status'] == 'active':
                role['status'] = 'warning'
            else:
                continue
            changes.append(self._log(role['status'], stableId=key))
        return changes

    def wake_specialist(self, stable_id, *, now=None):
        if self._specialist(stable_id)['status'] != 'sleeping':
            raise ValueError('Specialist is not sleeping.')
        role = self.spawn_specialist(stable_id, now=now)
        self._log('wake', stableId=stable_id)
        return role

    def start_task(self, topic, prompt, *, now=None):
        """Astra routes one requested work item. Strategy testing uses Atlas."""
        if topic not in ROUTES:
            raise ValueError('Unsupported research task.')
        prompt = _research_only(prompt)
        owner = ROUTES[topic]
        owner = self._specialist(owner).get('mergedInto', owner)
        self.spawn_specialist(owner, now=now)
        tasks = self._record['tasks']
        task = dict(taskId=len(tasks) + 1, topic=topic, prompt=prompt, stableId=owner, status='active')
        tasks.append(task)
        self._log('assign', **task)
        return _clean(task)

    def _task(self, task_id):
        tasks = self._record['tasks']
        if type(task_id) is not int or not 1 <= task_id <= len(tasks):
            raise ValueError('Unknown task.')
        task = tasks[task_id - 1]
        if task['status'] not in ('active', 'interrupted'):
            raise ValueError('Task is closed.')
        return task

    def interrupt_task(self, task_id):
        task = self._task(task_id)
        task['status'] = 'interrupted'
        return self._log('interrupt', **task)

    def cancel_task(self, task_id):
        task = self._task(task_id)
        task['status'] = 'cancelled'
        return self._log('cancel', **task)

    def reassign_task(self, task_id, stable_id, *, now=None):
        task = self._task(task_id)
        if stable_id not in ROUTES.values():
            raise ValueError('Nova must remain independent.')
        self.spawn_specialist(stable_id, now=now)
        task.update(stableId=stable_id, status='active')
        return self._log('reassign', **task)

    def merge_specialists(self, source, target, *, now=None):
        if source == target or source not in ROUTES.values() or target not in ROUTES.values():
            raise ValueError('Only distinct research specialists can merge.')
        role = self._specialist(source)
        if role['status'] == 'merged':
            raise ValueError('Specialist has already merged.')
        self.spawn_specialist(target, now=now)
        role.update(status='merged', mergedInto=target)
        for other in self._record['roles'].values():
            if other.get('mergedInto') == source:
                other['mergedInto'] = target
        for task in self._record['tasks']:
            if task['stableId'] == source and task['status'] in ('active', 'interrupted'):
                task['stableId'] = target
        return self._log('merge', source=source, target=target)

    def _save_claim(self, stable_id, claim, task_id=None):
        row = _clean(dict(claim, stableId=stable_id, taskId=task_id))
        bad = _invalid(row)
        if bad:
            raise ValueError('Missing or invalid financial evidence: ' + ', '.join(bad))
        self._record['handoffs'].append(row)
        self._record['references'] = []
        self._record['verification'] = _blocked('Nova verification pending.')
        return _clean(row)

    def answer_fact(self, question, fact):
        question = _research_only(question)
        row = self._save_claim('astra', fact)
        return self._log('fact', stableId='astra', question=question, metric=row['metric'],
                         kind=row.get('kind', 'fact'),
                         value=row['value'], units=row['units'], currency=row['currency'],
                         sourceUrl=row['sourceUrl'], timestamp=row['retrievedAt'])

    def submit_handoff(self, task_id, claim, *, now=None):
        task = self._task(task_id)
        owner = task['stableId']
        if task['status'] != 'active' or self._specialist(owner)['status'] not in ('active', 'warning'):
            raise ValueError('Task and specialist must be active.')
        timestamp = _timestamp(now)
        row = self._save_claim(owner, claim, task_id)
        self._specialist(owner).update(status='active', lastActive=timestamp)
        task['status'] = 'completed'
        self._log('report', stableId=owner, taskId=task_id)
        return row


def verify_session(session, references=(), *, nova_available=True, now=None):
    data = session._record
    data['verification'] = _blocked('Nova error. Verified summary blocked.')
    data['references'] = []
    available = nova_available is True and session._specialist('nova')['status'] in ('idle', 'active', 'warning')
    if available:
        try:
            session.spawn_specialist('nova', now=now)
            data['references'] = _clean(list(references))
        except Exception:
            return _clean(data['verification'])
    data['verification'] = verify_handoffs(data['handoffs'], data['references'], nova_available=available)
    return _clean(data['verification'])
