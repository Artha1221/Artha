"""Offline M7 gate. All values and sources are synthetic test fixtures."""
import json
import unittest
from unittest.mock import patch

from ecc.web import research_team as team


CLAIM = dict(symbol='DEMO', reportingPeriod='Q2 FY27', basis='consolidated',
             asOfDate='2026-09-30', sourceUrl='https://issuer.example/q2.pdf',
             companyTabUrl='/companies/DEMO#quarterly', units='crore', currency='INR',
             retrievedAt='2026-10-24T10:00:00+05:30', metric='revenue', value=240)
REFERENCE = dict(CLAIM, sourceUrl='https://exchange.example/q2.xbrl')


def saved_session():
    session = team.ResearchSession()
    task = session.start_task('filings', 'Check revenue', now=1)
    session.submit_handoff(task['taskId'], CLAIM, now=2)
    team.verify_session(session, [REFERENCE], now=3)
    return session


class NovaTests(unittest.TestCase):
    def blocked(self, result, field):
        self.assertEqual(result['verificationStatus'], 'unverified')
        self.assertIs(result['verifiedSummaryAllowed'], False)
        self.assertTrue(result[field])

    def incompatible(self, field, value):
        other = dict(CLAIM, symbol='PEER', companyTabUrl='/companies/PEER#quarterly', **{field: value})
        ref = dict(other, sourceUrl='https://exchange.example/peer.xbrl')
        result = team.verify_handoffs([CLAIM, other], [REFERENCE, ref])
        self.blocked(result, 'withheldComparisons')
        self.assertEqual(result['withheldComparisons'], [field])
        self.assertFalse(result['missingData'])

    def test_seed_wrong_quarter(self):
        self.incompatible('reportingPeriod', 'Q1 FY27')

    def test_seed_mixed_bases(self):
        self.incompatible('basis', 'standalone')

    def test_seed_restatement_even_when_totals_agree(self):
        revised = dict(REFERENCE, revisions=['2026-11-10 restatement'])
        result = team.verify_handoffs([CLAIM], [revised])
        self.blocked(result, 'disagreements')
        self.assertIn('restatement', result['disagreements'][0])

    def test_seed_incorrect_units(self):
        self.incompatible('units', 'million')

    def test_seed_missing_source(self):
        row = CLAIM.copy()
        del row['sourceUrl']
        result = team.verify_handoffs([row], [REFERENCE])
        self.blocked(result, 'missingData')
        self.assertIn('sourceUrl', result['missingData'][0])
        self.assertNotIn('sourceUrl', row)

    def test_seed_shared_bad_input(self):
        session = team.ResearchSession()
        for topic in ('models', 'filings'):
            task = session.start_task(topic, 'Check revenue')
            session.submit_handoff(task['taskId'], dict(CLAIM, value=241))
        result = team.verify_session(session, [REFERENCE])
        self.blocked(result, 'disagreements')
        self.assertEqual(len(result['disagreements']), 2)
        for role, issue in zip(('atlas', 'lyra'), result['disagreements']):
            self.assertIn(role, issue)
            self.assertIn('independent reference', issue)
        self.assertEqual([row['value'] for row in session.to_dict()['handoffs']], [241, 241])

    def test_no_votes_self_confirmation_or_ambiguous_references(self):
        for refs in ([], [CLAIM], [REFERENCE, REFERENCE], [dict(REFERENCE, asOfDate='2026-06-30')]):
            self.blocked(team.verify_handoffs([CLAIM, CLAIM], refs), 'missingData')
        self.blocked(team.verify_handoffs([], [REFERENCE]), 'missingData')
        self.incompatible('currency', 'USD')

    def test_specialist_sources_cannot_cross_confirm_each_other(self):
        reports = [dict(CLAIM, stableId='atlas'), dict(REFERENCE, stableId='lyra')]
        self.blocked(team.verify_handoffs(reports, reports), 'missingData')
        self.blocked(team.verify_handoffs([CLAIM], [dict(REFERENCE, restated=True)]), 'disagreements')

    def test_incomplete_reference_cannot_authorize_a_summary(self):
        for key in ('missingData', 'uncertainties', 'disagreements', 'missingAssumptions'):
            reference = dict(REFERENCE, **{key: ['Pending correction']})
            self.blocked(team.verify_handoffs([CLAIM], [reference]), 'missingData')

    def test_one_shot_inputs_still_require_verified_evidence(self):
        self.blocked(team.verify_handoffs(iter(())), 'missingData')
        bad = dict(CLAIM, value=0)
        self.blocked(team.verify_handoffs(iter([bad]), iter([REFERENCE])), 'disagreements')
        result = team.verify_handoffs(iter([CLAIM, CLAIM]), iter([REFERENCE]))
        self.assertTrue(result['verifiedSummaryAllowed'])

    def test_missing_or_invalid_fields_rejected_without_completing_task(self):
        session = team.ResearchSession()
        session.start_task('models', 'Check figures')
        before = session.to_dict()
        cases = [{k: v for k, v in CLAIM.items() if k != field} for field in CLAIM]
        cases += [dict(CLAIM, **change) for change in (
            dict(sourceUrl='http://issuer.example'), dict(sourceUrl='https:///missing'),
            dict(sourceUrl='https://user:pass@example.org'), dict(nseFilingUrl='file:///report'),
            dict(basis='mixed'), dict(companyTabUrl='/companies/OTHER#quarterly'),
            dict(companyTabUrl='/companies/DEMO#'), dict(asOfDate='2026-09-31'),
            dict(retrievedAt='2026-09-30'), dict(value=None), dict(value=float('nan')),
            dict(value=True), dict(value='240'), dict(currency=' '))]
        for row in cases:
            with self.subTest(row=row):
                with self.assertRaises(ValueError):
                    session.submit_handoff(1, row)
                self.assertEqual(session.to_dict(), before)
                self.blocked(team.verify_handoffs([row], [REFERENCE]), 'missingData')

    def test_recompute_ratio_percent_and_scenario_even_when_reference_agrees(self):
        for formula, inputs, correct in (
                ('ratio', dict(numerator=3, denominator=4), .75),
                ('percent', dict(numerator=3, denominator=4), 75),
                ('difference', dict(startValue=80, endValue=68), -12)):
            with self.subTest(formula=formula):
                claim = dict(CLAIM, formula=formula, formulaVersion='v1', value=correct, **inputs)
                result = team.verify_handoffs([claim], [dict(REFERENCE, value=correct)])
                self.assertTrue(result['verifiedSummaryAllowed'])
                wrong = dict(claim, value=correct + 1)
                result = team.verify_handoffs([wrong], [dict(REFERENCE, value=correct + 1)])
                self.blocked(result, 'disagreements')
                self.assertIn('arithmetic', result['disagreements'][0])

    def test_no_fabricated_assumptions_or_unsupported_formula(self):
        for denominator in (None, 0, False):
            row = dict(CLAIM, formula='ratio', numerator=240, denominator=denominator)
            self.blocked(team.verify_handoffs([row], [REFERENCE]), 'missingAssumptions')
        self.blocked(team.verify_handoffs([dict(CLAIM, formula='opaque')], [REFERENCE]), 'uncertainties')
        row = dict(CLAIM, missingAssumptions=['tax rate'], uncertainties=['pending audit'],
                   missingData=['cash flow'])
        result = team.verify_handoffs([row], [REFERENCE])
        for key in ('missingData', 'uncertainties', 'missingAssumptions'):
            self.blocked(result, key)
            self.assertIn(row[key][0], result[key][0])

    def test_nova_disabled_asleep_and_errored_revoke_a_pass(self):
        session = saved_session()
        self.assertEqual(session.to_dict()['verification']['verificationStatus'], 'verified')
        result = team.verify_session(session, [REFERENCE], nova_available=False)
        self.blocked(result, 'uncertainties')
        self.assertIn('Nova unavailable', result['uncertainties'][0])
        self.assertEqual(session.to_dict()['verification'], result)
        team.verify_session(session, [REFERENCE], now=5)
        session.check_idle(now=125)
        self.blocked(session.to_dict()['verification'], 'uncertainties')
        self.blocked(team.verify_session(session, [REFERENCE]), 'uncertainties')
        session.wake_specialist('nova', now=130)
        self.assertTrue(team.verify_session(session, [REFERENCE])['verifiedSummaryAllowed'])
        with patch.object(team, '_verify', side_effect=RuntimeError('sk-private')):
            result = team.verify_session(session, [REFERENCE])
        self.blocked(result, 'uncertainties')
        self.assertIn('Nova error', result['uncertainties'][0])
        self.assertNotIn('sk-private', json.dumps(session.to_dict()))

    def test_replay_rechecks_saved_pass_and_new_claim_invalidates_it(self):
        session = saved_session()
        record = session.to_dict()
        record['handoffs'][0]['value'] = 0
        restored = team.ResearchSession.from_dict(record)
        self.blocked(restored.to_dict()['verification'], 'disagreements')
        self.assertTrue(session.to_dict()['verification']['verifiedSummaryAllowed'])
        session.answer_fact('What is revenue?', CLAIM)
        self.blocked(session.to_dict()['verification'], 'uncertainties')


class TeamTests(unittest.TestCase):
    def setUp(self):
        self.session = team.ResearchSession()

    def test_fixed_roster_pinned_astra_and_independent_nova(self):
        roles = self.session.to_dict()['roles']
        self.assertEqual(team.MAX_ROLES, 6)
        self.assertEqual(set(roles), {'astra', 'atlas', 'lyra', 'vega', 'orion', 'nova'})
        self.assertIs(roles['astra']['pinned'], True)
        for role in ('astra', 'strategist'):
            with self.assertRaises(ValueError):
                self.session.spawn_specialist(role)
        with self.assertRaises(ValueError):
            self.session.rename_specialist('astra', 'Other')
        for role in ('astra', 'nova'):
            with self.assertRaises(ValueError):
                self.session.merge_specialists(role, 'atlas')
        for role, key, value in (('astra', 'pinned', False), ('vega', 'stableId', 'other'),
                                 ('nova', 'status', 'merged')):
            data = self.session.to_dict()
            data['roles'][role][key] = value
            with self.assertRaises(ValueError):
                team.ResearchSession.from_dict(data)
        data = self.session.to_dict()
        del data['roles']['astra']
        with self.assertRaises(ValueError):
            team.ResearchSession.from_dict(data)

    def test_astra_direct_fact_has_citation_and_no_specialist(self):
        answer = self.session.answer_fact('What is revenue?', CLAIM)
        self.assertEqual((answer['stableId'], answer['value']), ('astra', 240))
        self.assertEqual(answer['sourceUrl'], CLAIM['sourceUrl'])
        self.assertEqual(answer['timestamp'], CLAIM['retrievedAt'])
        record = self.session.to_dict()
        self.assertFalse(record['tasks'])
        self.assertEqual([k for k, r in record['roles'].items() if r['status'] == 'active'], ['astra'])

    def test_only_required_roles_and_no_seventh_strategist(self):
        for topic, role in [('strategyTesting', 'atlas'), ('risk', 'vega')]:
            task = self.session.start_task(topic, 'Test historical scenario')
            self.assertEqual(task['stableId'], role)
        roles = self.session.to_dict()['roles']
        self.assertEqual({k for k, r in roles.items() if r['status'] == 'active'}, {'astra', 'atlas', 'vega'})
        self.assertEqual(len(roles), 6)
        with self.assertRaises(ValueError):
            self.session.reassign_task(1, 'nova')

    def test_lifecycle_and_json_replay(self):
        s = self.session
        s.start_task('models', 'Compare ratios')
        s.rename_specialist('atlas', 'Analyst')
        self.assertEqual(s.to_dict()['roles']['atlas']['stableId'], 'atlas')
        s.interrupt_task(1)
        with self.assertRaises(ValueError):
            s.submit_handoff(1, CLAIM)
        s.reassign_task(1, 'orion')
        s.merge_specialists('orion', 'vega')
        self.assertEqual(s.to_dict()['tasks'][0]['stableId'], 'vega')
        self.assertEqual(s.start_task('peers', 'Compare peers')['stableId'], 'vega')
        s.cancel_task(1)
        with self.assertRaises(ValueError):
            s.reassign_task(1, 'lyra')
        report = s.submit_handoff(2, CLAIM)
        self.assertEqual(report['stableId'], 'vega')
        restored = team.ResearchSession.from_dict(json.loads(json.dumps(s.to_dict())))
        self.assertEqual(restored.replay_session().to_dict(), s.to_dict())
        self.assertEqual([e['event'] for e in s.to_dict()['transcript']],
                         ['assign', 'rename', 'interrupt', 'reassign', 'merge', 'assign', 'cancel', 'report'])

    def test_idle_boundaries_and_sleep_recovery(self):
        for idle, warning in ((120, 30), (10, 2)):
            s = team.ResearchSession(idle_seconds=idle, warning_seconds=warning)
            task = s.start_task('risk', 'Check risk', now=0)
            self.assertFalse(s.check_idle(now=idle - warning - .01))
            self.assertEqual(s.check_idle(now=idle - warning), [dict(event='warning', stableId='vega')])
            self.assertFalse(s.check_idle(now=idle - .01))
            self.assertEqual(s.check_idle(now=idle), [dict(event='sleeping', stableId='vega')])
            with self.assertRaises(ValueError):
                s.submit_handoff(1, CLAIM)
            restored = s.replay_session()
            restored.wake_specialist('vega', now=idle + 1)
            self.assertEqual(restored.to_dict()['tasks'], [task])
            self.assertFalse(restored.check_idle(now=idle + 2))
            restored.submit_handoff(1, CLAIM)

    def test_invalid_clock_does_not_partially_save_a_report(self):
        s = saved_session()
        s.start_task('risk', 'Review projections', now=4)
        before = s.to_dict()
        with self.assertRaises(ValueError):
            s.submit_handoff(2, CLAIM, now=float('nan'))
        self.assertEqual(s.to_dict(), before)

    def test_hypothetical_pnl_is_never_realized(self):
        hypothetical = dict(CLAIM, metric='pnl', kind='hypotheticalPnl')
        realized = dict(REFERENCE, metric='pnl', kind='realizedTransaction')
        with self.assertRaises(ValueError):
            self.session.answer_fact('What was PnL?', dict(CLAIM, metric='pnl'))
        self.assertEqual(self.session.answer_fact('What was PnL?', hypothetical)['kind'], 'hypotheticalPnl')
        result = team.verify_handoffs([hypothetical], [realized])
        self.assertFalse(result['verifiedSummaryAllowed'])
        self.assertIn('kind', team.verify_handoffs([hypothetical, realized])['withheldComparisons'])
        for row in (hypothetical, realized):
            task = self.session.start_task('risk', 'Review PnL')
            self.assertEqual(self.session.submit_handoff(task['taskId'], row)['kind'], row['kind'])

    def test_execution_and_investment_decisions_refused(self):
        for request in ('buy DEMO', 'should I sell?', 'tradeDecision', 'place_order',
                        'deploy strategy', 'strategyDeployment', 'control broker account'):
            with self.subTest(request=request):
                with self.assertRaises(ValueError):
                    self.session.start_task('risk', request)
                with self.assertRaises(ValueError):
                    self.session.ask_provider(request)
                with self.assertRaises(ValueError):
                    self.session.answer_fact(request, CLAIM)
        self.assertFalse(self.session.to_dict()['transcript'])
        self.session.start_task('models', 'Check revenue')
        with self.assertRaises(ValueError):
            self.session.submit_handoff(1, dict(CLAIM, action='placeOrder'))


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.session = saved_session()
        self.a = team.LocalAdapter()
        self.b = team.LocalAdapter()
        for name, adapter in [('provider_a', self.a), ('provider_b', self.b)]:
            self.session.register_provider(name, adapter, status='verified', paid=False)

    def test_permissions_separate_from_role_count(self):
        s = team.ResearchSession()
        self.assertEqual(set(s.providers), {'chatgpt', 'codex', 'claude', 'gemini', 'deepseek', 'local'})
        self.assertEqual(s.providers['local'], dict(status='verified', paid=False))
        for status in ('proposed', 'restricted', 'unavailable'):
            s.register_provider('remote', self.a, status=status, paid=True)
            with self.assertRaises(ValueError):
                team.switch_provider(s, 'remote')
        with self.assertRaises(ValueError):
            s.register_provider('remote', self.a, status='approved', paid=True)
        self.assertEqual(len(s.to_dict()['roles']), 6)

    def test_switch_replays_exact_record_and_routes_next_request_to_b(self):
        s = self.session
        team.switch_provider(s, 'provider_a')
        self.assertEqual(s.ask_provider('Session status')['providerId'], 'provider_a')
        s.start_task('peers', 'Compare peers', now=4)
        record = json.loads(json.dumps(s.to_dict(), allow_nan=False))
        self.assertEqual(s.replay_session().to_dict(), record)
        self.assertTrue(team.switch_provider(s, 'provider_b')['connected'])
        self.assertEqual(self.b.record, record)
        self.assertEqual(s.to_dict(), record)
        with patch.object(self.b, 'respond', wraps=self.b.respond) as respond:
            answer = s.ask_provider('Session status')
            respond.assert_called_once_with(record, 'Session status')
        self.assertEqual(answer['providerId'], 'provider_b')
        self.assertIn('Tasks: 2. Reports: 1.', answer['answer'])
        self.assertIn('verified', answer['answer'])
        self.assertNotEqual(self.a.record, self.b.record)

    def test_disconnect_or_failure_preserves_work_without_paid_fallback(self):
        s = self.session
        paid = team.LocalAdapter()
        s.register_provider('paid', paid, status='verified', paid=True)
        before = s.to_dict()
        with patch.object(paid, 'resume') as resume, patch.object(paid, 'respond') as respond:
            team.switch_provider(s, 'provider_a')
            with patch.object(self.a, 'respond', side_effect=ConnectionError('sk-private')):
                result = s.ask_provider('Session status')
            self.assertEqual(result, dict(connected=False, providerId=None, savedWorkPreserved=True))
            self.assertEqual(s.ask_provider('Retry'), result)
            self.assertEqual(s.to_dict(), before)

            def break_connection(record):
                record['handoffs'].clear()
                raise ConnectionError('password=private')

            with patch.object(self.b, 'resume', side_effect=break_connection):
                self.assertEqual(team.switch_provider(s, 'provider_b'), result)
            self.assertIsNone(s.provider_id)
            self.assertEqual(s.to_dict(), before)
            team.switch_provider(s, 'provider_b')
            self.assertEqual(self.b.record, before)
            self.assertEqual(s.disconnect(), result)
            resume.assert_not_called()
            respond.assert_not_called()

    def test_redaction_before_logging_saving_restoring_and_provider_access(self):
        s = self.session
        secrets = ('sk-proj-EXAMPLE123', 'AIzaSampleKey456', 'TokenValue789',
                   'KeyValue001', 'PassValue002', 'two words', 'nested key', 'jwt.payload.sig')
        prompt = ('sk-proj-EXAMPLE123 AIzaSampleKey456 Bearer TokenValue789 '
                  'api_key=KeyValue001 password=PassValue002 "password": "two words"')
        s.start_task('risk', prompt)
        s.rename_specialist('vega', 'Bearer jwt.payload.sig')
        s.submit_handoff(2, dict(CLAIM, revisions=[{'apiKey': 'nested key', 'providerPassword': 'two words'}]))
        team.switch_provider(s, 'provider_a')
        with patch.object(self.a, 'respond', return_value=prompt) as respond:
            reply = s.ask_provider(prompt)
        data = s.to_dict()
        data['transcript'].append({'password': 'two words', 'text': prompt + ' password is PassValue002'})
        restored = team.ResearchSession.from_dict(data)
        for item in (reply, respond.call_args.args, s._record['transcript'], s.to_dict(),
                     self.a.record, restored.to_dict()):
            encoded = json.dumps(item)
            self.assertIn('[REDACTED]', encoded)
            for secret in secrets:
                self.assertNotIn(secret, encoded)
