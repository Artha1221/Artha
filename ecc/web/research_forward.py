"""Render dated source estimates without extending their published horizons."""


def table(headers, rows):
    return '\n'.join('| ' + ' | '.join(map(str, row)) + ' |' for row in [headers, ['---'] * len(headers), *rows])


def source_card(entry, sources):
    source = sources[entry['source']]
    return '\n\n'.join([
        f"### {entry['kind']} · {source['publisher']} · {source['date']}",
        f"[Open original source]({source['url']}) · {source['title']} · {entry['basis']}",
        source.get('note', ''), entry.get('note', '')]).strip()


def eps_reference(symbol, library):
    sources = library.get('sources', {})
    for entry in sorted(library.get('companies', {}).get(symbol, []), key=lambda e: sources[e['source']]['date'], reverse=True):
        if not entry.get('valuation'):
            continue
        for metric in entry.get('metrics', []):
            is_book = metric['name'] == entry.get('sensitivityMetric') and 'book value per share' in metric['name'].lower()
            if ('EPS' in metric['name'] or is_book) and metric['unit'] == '₹ per share':
                values = {period: float(value) for period, value in metric['values'].items()}
                if all(value > 0 for value in values.values()):
                    return {'source': {**sources[entry['source']], 'basis': entry['basis'], 'caution': entry.get('note', '')},
                            'estimates': values, 'epsLabel': metric['name'], 'target': entry['valuation']['target'],
                            'inputKey': 'book' if is_book else 'eps', 'multipleLabel': 'P/ABV' if is_book else 'P/E'}
    return None


def sections(symbol, original, library):
    sources = library.get('sources', {})
    records = sorted(library.get('companies', {}).get(symbol, []), key=lambda e: sources[e['source']]['date'], reverse=True)
    previous = {s['name']: s for s in original}
    valuation = previous.get('Valuation', {}).get('markdown', '')
    model = symbol in ('HDFCBANK', 'BSOFT', 'ZENSARTECH', 'ECLERX') or any(
        marker in valuation for marker in ('Residual-income value', 'Value per share (base case)'))

    forecasts, targets = [], []
    for entry in records:
        card = source_card(entry, sources)
        if entry.get('metrics'):
            periods = list(dict.fromkeys(period for metric in entry['metrics'] for period in metric['values']))
            rows = [[f"{m['name']} ({m['unit']})", *[m['values'].get(p, 'Not published') for p in periods]] for m in entry['metrics']]
            forecasts.append(card + '\n\n' + table(['Metric', *periods], rows))
        if entry.get('valuation'):
            v = entry['valuation']
            targets.append(card + '\n\n' + table(['Publisher valuation', 'As published'], [
                ['Dated price target', f"₹{v['target']:,.2f} per share"], ['Method / horizon', v['basis']]]) +
                '\n\nThis is the publisher’s dated opinion, not an Artha fair value or a current price target. Per-share figures retain the report’s corporate-action basis; no current upside is inferred.')

    forecast_text = '\n\n'.join(forecasts) if forecasts else 'No verified company-specific forecast is available in the reviewed forward sources. Historical results and sector growth estimates are not substituted for this company’s future results. No future-year figures are filled in.'
    forecast_text += '\n\nOnly the periods explicitly supplied by each source are shown. E denotes a publisher estimate. Estimates and guidance are not actual results. Different dates, currencies, fiscal calendars and accounting scopes must not be blended.'
    if model:
        forecast_text += '\n\nThe separately labelled Model assumptions and Scenario lab contain hypothetical Artha calculations, not published earnings forecasts.'
    replacements = {'Forecast': {'name': 'Forecast', 'title': 'Forecast', 'status': 'Sourced estimates' if forecasts else 'Forecast unavailable', 'markdown': forecast_text}}

    method = ('\n\n### ' + ('Illustrative Artha valuation' if model else 'Valuation method and limitations') + '\n\n' + valuation) if valuation else ''
    target_text = '\n\n'.join(targets) if targets else 'No verified publisher price target is available in the reviewed forward sources. An unavailable valuation is not a zero value.'
    if model:
        target_text += '\n\nArtha model values use explicit hypothetical assumptions and dated reference inputs. They are not company guidance or broker targets.'
    replacements['Valuation'] = {'name': 'Valuation', 'title': 'Valuation and source dates', 'status': 'Dated publisher view' if targets else 'Illustrative model' if model else 'Method only' if valuation else 'Valuation unavailable', 'markdown': target_text + method}
    scenario_text = previous.get('Scenarios', {}).get('markdown', 'No validated numerical scenario is available from the captured company data. A bull or bear price cannot be inferred from historical prices or sector growth alone. Scenario lab explains any missing model inputs.')
    replacements['Scenarios'] = {'name': 'Scenarios', 'title': 'Scenarios and limitations', 'status': 'Illustrative scenarios' if previous.get('Scenarios') else 'Not available', 'markdown': 'Scenarios are hypothetical sensitivities, not published future results or assigned probabilities.\n\n' + scenario_text}

    reference = eps_reference(symbol, library)
    if reference and not model and 'Reference-period operating cash' not in scenario_text:
        replacements['Scenarios'] = {'name': 'Scenarios', 'title': 'Sourced sensitivity reference', 'status': 'Sensitivity reference',
            'markdown': '\n\n'.join([
                'Scenario lab lets you change the published per-share input and a chosen valuation multiple. These are hypothetical arithmetic sensitivities, not additional forecasts or probabilities.',
                f"Reference: {reference['source']['publisher']}, {reference['source']['date']}. [Open original report]({reference['source']['url']}).",
                table(['Published period', reference['epsLabel'] + ' (₹ per share)'], [[p, v] for p, v in reference['estimates'].items()]),
                f"Illustrative value = {reference['epsLabel']} × chosen {reference['multipleLabel']}. The starting multiple is the dated target divided by the last published per-share input. This ratio is only an arithmetic reference; it does not reproduce a publisher's SOTP, EV/EBITDA or other valuation bridge.",
                reference['source']['basis'], reference['source'].get('caution', '')])}

    if records:
        source_text = previous.get('Sources', {}).get('markdown', '')
        forward_links = '\n'.join(f"- [{sources[e['source']]['publisher']} — {sources[e['source']]['title']} — {sources[e['source']]['date']}]({sources[e['source']]['url']})" for e in records)
        replacements['Sources'] = {'name':'Sources', 'title':'Sources', 'markdown':source_text + '\n\n### Forward research sources\n\n' + forward_links}

    result = [replacements.get(s['name'], s) for s in original]
    for name, item in replacements.items():
        if name not in previous:
            result.append(item)
    if model and 'Model assumptions' not in previous and 'Forecast' in previous:
        position = next(i for i, s in enumerate(result) if s['name'] == 'Forecast') + 1
        result.insert(position, {**previous['Forecast'], 'name': 'Model assumptions', 'title': 'Illustrative model assumptions', 'status': 'Illustrative model',
            'markdown': 'Saved Artha model inputs and projections. These years are hypothetical model periods, not a publisher’s forecast horizon. Read the original reference dates and assumptions below.\n\n' + previous['Forecast']['markdown']})
    return result
