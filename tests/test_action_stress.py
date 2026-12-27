"""Exercise one-use approval boundaries without real files or model calls."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from random import Random
from threading import Barrier
from unittest import TestCase
from unittest.mock import Mock, patch

from wayne.actions.proposal import Decision, Operation, Outcome, Simulation
from wayne.actions.registry import lookup


class ApprovalStressTests(TestCase):
    def setUp(self):
        spec = lookup(Operation.READ)
        self.read = Mock(wraps=spec.simulate)
        self.enterContext(patch("wayne.actions.proposal.lookup",
                                return_value=replace(spec, simulate=self.read)))
        self.target = "Falcon/README.md"

    def test_reinitialized_preview_cannot_redirect_approval(self):
        session = Simulation()
        proposal = session.propose(Operation.READ, self.target)
        proposal.__init__(Operation.READ, "Falcon/src/alu.py")
        result = session.decide(proposal, decision=Decision.APPROVE_ONCE)
        self.assertIs(result.outcome, Outcome.INVALID)
        proposal.__init__(Operation.READ, self.target)
        self.assertIs(session.decide(proposal, decision=Decision.APPROVE_ONCE).outcome,
                      Outcome.INVALID)
        self.read.assert_not_called()

    def test_simultaneous_decisions_dispatch_once(self):
        session = Simulation()
        proposal = session.propose(Operation.READ, self.target)
        ready = Barrier(8, timeout=5)

        def approve(_):
            ready.wait()
            return session.decide(proposal, decision=Decision.APPROVE_ONCE).outcome

        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(approve, range(8)))
        self.assertEqual(outcomes.count(Outcome.SIMULATED), 1)
        self.assertEqual(outcomes.count(Outcome.INVALID), 7)
        self.read.assert_called_once_with(self.target)

    def test_mixed_decisions_across_sessions(self):
        rng = Random(127)
        sessions = [Simulation() for _ in range(3)]
        pending = [None] * len(sessions)
        previews = []
        expected = []
        for _ in range(1000):
            index = rng.randrange(len(sessions))
            session = sessions[index]
            if not previews or rng.random() < 0.45:
                target = rng.choice([self.target, "Falcon/src/alu.py"])
                pending[index] = session.propose(Operation.READ, target)
                previews.append(pending[index])
                continue
            current = pending[index]
            pending[index] = None
            preview = current if current and rng.random() < 0.6 else rng.choice(previews)
            choice = rng.choice([Decision.APPROVE_ONCE, Decision.DENY, True, "yes"])
            if preview is not current:
                outcome = Outcome.INVALID
            elif choice is Decision.APPROVE_ONCE:
                outcome = Outcome.SIMULATED
                expected.append(preview.target)
            else:
                outcome = Outcome.DENIED
            result = session.decide(preview, decision=choice)
            self.assertIs(result.outcome, outcome)
            self.assertEqual(result.content is not None, outcome is Outcome.SIMULATED)
        self.assertTrue(expected)
        self.assertEqual([call.args[0] for call in self.read.call_args_list], expected)
