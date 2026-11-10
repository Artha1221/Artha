"""Company explorer data, retaining the captured source scopes and model inputs."""
from functools import lru_cache
import math
from research_data import company, directory, FORWARD
from research_scenarios import config, calculate
from research_forward import eps_reference


@lru_cache(maxsize=600)
def valuations(symbol):
    cfg = config(symbol)
    methods = []
    if cfg.get('kind') and not cfg.get('output'):
        choices = [('default', cfg['kind'])]
        if cfg['kind'] == 'Bank residual income':
            choices.append(('ddm', 'Dividend discount model'))
        for key, label in choices:
            cases = []
            fields = {f['key']: f for f in cfg['fields']}
            for name, shift in [('Bear', 1), ('Base', 0), ('Bull', -1)]:
                changes = {}
                if shift:
                    f = fields['discount_rate']
                    changes['discount_rate'] = min(f['max'], max(f['min'], f['base'] + shift))
                result = calculate(symbol, changes, key)
                cases.append({'label': name, 'value': result['value'], 'thesis':
                    'Saved operating assumptions and terminal growth; ' +
                    ('discount rate increased by 1 percentage point.' if shift == 1 else
                     'discount rate decreased by 1 percentage point.' if shift == -1 else 'saved discount rate.'), 'assumptions': changes})
            methods.append({'id': key, 'label': label, 'cases': cases, 'period': cfg['period'],
                            'fields': cfg['fields'], 'note': 'Illustrative model sensitivity. ' + ('DDM and residual income reconcile under the same clean-surplus assumptions. ' if cfg['kind'] == 'Bank residual income' else '') + ('Rounded source inputs.' if cfg.get('exact') is False else 'Saved model inputs.')})
    reference = eps_reference(symbol, FORWARD)
    if reference:
        period = list(reference['estimates'])[-1]
        multiple = reference['target'] / reference['estimates'][period]
        methods.append({'id': 'multiple', 'label': reference['multipleLabel'] + ' sensitivity',
            'period': period + ' · ' + reference['source']['date'],
            'fields': [{'key':'per_share','label':reference['epsLabel'],'base':reference['estimates'][period],'min':.01,'max':100000,'step':'any','unit':'₹ per share'},
                       {'key':'multiple','label':reference['multipleLabel'],'base':multiple,'min':.01,'max':1000,'step':'any','unit':'×'}],
            'note': 'Relative valuation, not an independent intrinsic-value model. Starting multiple = dated publisher target / published per-share estimate; this does not replicate the publisher valuation bridge.',
            'cases': [{'label': name, 'value': reference['estimates'][period] * multiple * factor,
                       'thesis': f"Published {period} {reference['epsLabel']} held constant; {reference['multipleLabel']} multiple {multiple * factor:.2f}× ({factor:.0%} of reference)."}
                      for name, factor in [('Bear', .8), ('Base', 1), ('Bull', 1.2)]]})
    return {'methods': methods, 'default': methods[0]['id'] if methods else None,
            'reason': cfg.get('reason', 'Per-share valuation inputs are unavailable for this company.'),
            'price': cfg.get('price'), 'priceContext': cfg.get('period', reference['source']['date'] if reference else '')}


@lru_cache(maxsize=600)
def explorer(symbol):
    c = company(symbol)
    related = [r for r in directory() if r['symbol'] != symbol and r['subtype'] == c['subtype']][:6]
    peers = []
    for r in related:
        peer = company(r['symbol'])
        try:
            v = valuations(r['symbol'])
        except (KeyError, ValueError, IndexError, TypeError):
            v = {'methods': [], 'price': None}
        default = next(iter(v['methods']), None)
        base = next((x['value'] for x in default['cases'] if x['label'] == 'Base'), None) if default else None
        peers.append({**r, 'value': base, 'referencePrice': v['price'], 'method': default['label'] if default else None,
                      'valuationPeriod': default['period'] if default else '', 'annual': peer['annual'], 'ratios': peer['ratios'], 'basis': peer['basis']})
    records = [{**e, 'sourceInfo': FORWARD['sources'][e['source']]} for e in FORWARD.get('companies', {}).get(symbol, [])]
    return {'valuation': valuations(symbol), 'peers': peers, 'forward': records}


def custom_valuation(symbol, payload):
    """Recalculate all three cases using only a supported company method."""
    if not isinstance(payload, dict) or set(payload) != {'method', 'assumptions'}:
        raise ValueError('Choose a method and its assumptions.')
    methods = valuations(symbol)['methods']
    method = next((m for m in methods if m['id'] == payload['method']), None)
    if method is None:
        raise ValueError('This valuation method is not available for this company.')
    changes = payload['assumptions']
    fields = {f['key']: f for f in method['fields']}
    if not isinstance(changes, dict) or set(changes) - fields.keys():
        raise ValueError('Unknown valuation assumptions.')
    inputs = {k: f['base'] for k, f in fields.items()}
    for key, value in changes.items():
        f = fields[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not f['min'] <= value <= f['max']:
            raise ValueError(f"{f['label']} must be between {f['min']} and {f['max']}.")
        inputs[key] = value
    cases = []
    if method['id'] == 'multiple':
        for label, factor in [('Bear', .8), ('Base', 1), ('Bull', 1.2)]:
            cases.append({'label': label, 'value': inputs['per_share'] * inputs['multiple'] * factor,
                          'thesis': f"Per-share input ₹{inputs['per_share']:,.2f} held constant; chosen multiple {inputs['multiple'] * factor:.2f}× ({factor:.0%} of your base multiple)."})
    else:
        calculate(symbol, inputs, method['id'])  # Validate the base economic domain before sensitivities.
        for label, shift in [('Bear', 1), ('Base', 0), ('Bull', -1)]:
            point = dict(inputs)
            f = fields['discount_rate']
            point['discount_rate'] = min(f['max'], max(f['min'], inputs['discount_rate'] + shift))
            thesis = f"Your operating inputs and terminal growth held constant; discount rate {point['discount_rate']:.2f}%"
            thesis += f" ({point['discount_rate'] - inputs['discount_rate']:+.2f} percentage points vs your base)."
            try:
                value = calculate(symbol, point, method['id'])['value']
            except ValueError as error:
                value = None
                thesis += ' Case unavailable: ' + str(error)
            cases.append({'label':label, 'value':value, 'thesis':thesis, 'assumptions':point})
    return {'method':method['id'], 'cases':cases, 'inputs':inputs}
