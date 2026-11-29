import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sprint62_benchmark as r

REPO = Path(__file__).resolve().parents[1]
EV = r.bind(REPO)


class Clock:
    def __init__(self):
        self.t = 100.0
        self.waits = []
    def monotonic(self):
        return self.t
    def sleep(self, delay):
        self.waits.append(delay)
        self.t += delay


class RecoveryTests(unittest.TestCase):
    def test_shared_transport_generator_judge_spacing(self):
        clock = Clock()
        limiter = r.RateLimiter(10, clock=clock.monotonic, sleep=clock.sleep)
        starts = []
        models = SimpleNamespace(generate_content=lambda **kw: starts.append(clock.t))
        with tempfile.TemporaryDirectory() as tmp:
            control = SimpleNamespace(journal=r.Journal(tmp), cross_process_gate=0)
            generator = r.Transport(models, limiter, control)
            judge = r.Transport(models, limiter, control)
            generator.generate_content()
            judge.generate_content()
            generator.generate_content()
        self.assertEqual(starts, [100, 106, 112])
        self.assertEqual(clock.waits, [6, 6])

    def test_slow_request_does_not_sleep_again(self):
        c = Clock()
        limiter = r.RateLimiter(10, clock=c.monotonic, sleep=c.sleep)
        limiter.wait()
        c.t += 9
        limiter.wait()
        self.assertEqual(c.waits, [])

    def test_custom_rate_and_bad_limits(self):
        c = Clock()
        limiter = r.RateLimiter(5, clock=c.monotonic, sleep=c.sleep)
        limiter.wait(); limiter.wait()
        self.assertEqual(c.waits, [12])
        for value in (0, -1, 15, float('nan')):
            with self.assertRaises(ValueError): r.RateLimiter(value)

    def test_retry_after_seconds_date_and_invalid(self):
        self.assertEqual(r.retry_after({'Retry-After': '120'}, timestamp=0), 120)
        self.assertEqual(r.retry_after({'retry-after': 'Thu, 01 Jan 1970 00:02:00 GMT'}, timestamp=0), 120)
        self.assertEqual(r.retry_after({'Retry-After': 'Thu, 01 Jan 1970 00:00:00 GMT'}, timestamp=60), 0)
        for value in ('garbage', '-1', 'nan', 'inf'):
            self.assertIsNone(r.retry_after({'Retry-After': value}))

    def checkpoint(self, tmp):
        return EV.Checkpoint(Path(tmp) / 'run', {'fixture': True})

    def test_budget_and_cached_success_never_repeated(self):
        with tempfile.TemporaryDirectory() as tmp:
            cp = self.checkpoint(tmp)
            cp.call('hybrid/HR01/generation', lambda: 'original')
            journal = r.Journal(cp.directory)
            control = r.Control(cp, journal, 1, EV)
            cached = Mock(side_effect=AssertionError('repeated'))
            self.assertEqual(control.call('hybrid/HR01/generation', cached), 'original')
            control.call('hybrid/HR02/generation', lambda: 'new')
            with self.assertRaises(r.BatchStop): control.call('hybrid/HR03/grounding', cached)
            cached.assert_not_called()
            self.assertEqual(control.used, 1)
            self.assertFalse(journal.uncertain())

    def test_429_stops_and_persists_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp:
            cp = self.checkpoint(tmp)
            journal = r.Journal(cp.directory)
            control = r.Control(cp, journal, 10, EV)
            def quota():
                control.retry_seconds = 120
                raise EV.JudgeError('safe', http_code=429, category='quota/rate limit')
            with patch.object(r, 'now', return_value=1000):
                with self.assertRaises(r.BatchStop): control.call('hybrid/HR01/grounding', quota)
                self.assertEqual(cp.state['stages']['hybrid/HR01/grounding']['error']['http_code'], 429)
                with self.assertRaises(ValueError): journal.gate()
            self.assertEqual(journal.events[-1]['not_before'], 1120)
            later = Mock()
            with self.assertRaises(r.BatchStop): control.call('hybrid/HR02/coverage', later)
            later.assert_not_called()
            with patch.object(r, 'now', return_value=1121): journal.gate()

    def test_capture_retry_after_before_judge_suppresses_exception(self):
        class HttpError(Exception): pass
        exc = HttpError('private provider details')
        exc.response = SimpleNamespace(headers={'Retry-After': '99', 'Authorization': 'secret'})
        c = Clock()
        with tempfile.TemporaryDirectory() as tmp:
            control = SimpleNamespace(journal=r.Journal(tmp), cross_process_gate=0)
            proxy = r.Transport(SimpleNamespace(generate_content=Mock(side_effect=exc)), r.RateLimiter(clock=c.monotonic, sleep=c.sleep), control)
            with self.assertRaises(HttpError): proxy.generate_content()
            self.assertEqual(control.retry_seconds, 99)
            self.assertNotIn('secret', control.journal.path.read_text())

    def test_unknown_inflight_blocks_new_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = r.Journal(tmp)
            journal.add('started', stage='hybrid/HR01/generation', attempt_id='uncertain')
            with self.assertRaises(ValueError): r.Journal(tmp).gate()

    def test_no_retrieval_or_embeddings_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            cp = self.checkpoint(tmp)
            control = r.Control(cp, r.Journal(cp.directory), 10, EV)
            fn = Mock()
            for stage in ('hybrid/HR01/retrieval', 'embedding/hash'):
                with self.assertRaises(r.BatchStop): control.call(stage, fn)
            fn.assert_not_called()

    def test_terminal_error_reused_until_explicit_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            cp = self.checkpoint(tmp)
            cp.state['stages']['hybrid/HR01/generation'] = {'error': {'http_code':429}, 'attempts':1}
            cp.save()
            control = r.Control(cp, r.Journal(cp.directory), 10, EV)
            fn = Mock()
            with self.assertRaises(EV.StageFailure): control.call('hybrid/HR01/generation', fn)
            fn.assert_not_called()
            self.assertEqual(control.used, 0)

    def test_replay_missing_stage_never_invokes_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            cp = self.checkpoint(tmp)
            fn = Mock()
            with self.assertRaises(EV.StageFailure): r.replay_checkpoint(cp, EV).call('hybrid/HR01/generation', fn)
            fn.assert_not_called()
            self.assertEqual(cp.state['stages'], {})



    def test_explicit_release_archives_error_and_keeps_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            cp = self.checkpoint(tmp)
            key = 'hybrid/HR01/grounding'
            record = {'error':{'http_code':429}, 'attempts':1}
            cp.state['stages'][key] = record; cp.save()
            r.write(cp.directory / 'report.json', {'experiments':[]})
            r.release(cp.directory, cp, [key], EV)
            self.assertNotIn(key, cp.state['stages'])
            archive = next(cp.directory.glob('retry-archive-*.json'))
            self.assertEqual(r.read(archive), {key:record})
            self.assertEqual(cp.state['identity'], {'fixture':True})


if __name__ == '__main__':
    unittest.main()
