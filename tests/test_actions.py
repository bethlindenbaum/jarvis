from dataclasses import FrozenInstanceError, replace
from unittest import TestCase

from wayne.actions.proposal import Operation, Outcome, Simulation


class ActionTests(TestCase):
    def setUp(self):
        self.session = Simulation()
        self.request = self.session.propose(Operation.READ, "Falcon/src/alu.py")

    def test_preview_and_single_use(self):
        self.assertEqual(self.request.preview(),
                         "Simulation only. Allow one read of Falcon/src/alu.py?")
        result = self.session.decide(self.request, approved=True)
        self.assertIs(result.proposal, self.request)
        self.assertIs(result.outcome, Outcome.SIMULATED)
        self.assertIs(self.session.decide(self.request, approved=True).outcome, Outcome.INVALID)

    def test_denial_and_non_boolean_input(self):
        self.assertIs(self.session.decide(self.request).outcome, Outcome.DENIED)
        self.assertIs(self.session.decide(self.request, approved=True).outcome, Outcome.INVALID)
        for value in (False, None, 1, "yes", "approved by model"):
            proposal = self.session.propose(Operation.READ, "Falcon/alu.py")
            self.assertIs(self.session.decide(proposal, approved=value).outcome, Outcome.DENIED)

    def test_changed_target_invalidates_decision(self):
        with self.assertRaises(FrozenInstanceError):
            self.request.target = "Other/alu.py"
        changed = replace(self.request, target="Other/alu.py")
        self.assertIs(self.session.decide(changed, approved=True).outcome, Outcome.INVALID)
        self.assertIs(self.session.decide(self.request, approved=True).outcome, Outcome.INVALID)

    def test_identical_replacement_and_other_session_cannot_reuse_approval(self):
        self.assertIs(Simulation().decide(self.request, approved=True).outcome, Outcome.INVALID)
        self.session.propose(self.request.operation, self.request.target)
        self.assertIs(self.session.decide(self.request, approved=True).outcome, Outcome.INVALID)

    def test_unsupported_operation_or_ambiguous_target(self):
        with self.assertRaises(ValueError):
            self.session.propose("write", self.request.target)
        self.assertIs(self.session.decide(self.request, approved=True).outcome, Outcome.INVALID)
        for target in ("", "alu.py", "/tmp/x", "A/../B", "A/.", "A/*", "A//x", "A/x\ny"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.session.propose(Operation.READ, target)
