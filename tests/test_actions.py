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


class RegistryTests(TestCase):
    def test_registry_is_closed_and_permission_is_derived(self):
        from wayne.actions.registry import ACTIONS, Permission, lookup

        self.assertEqual(set(ACTIONS), set(Operation))
        read = lookup(Operation.READ)
        proposal = Simulation().propose(Operation.READ, "Falcon/alu.py")
        self.assertIs(proposal.permission, Permission.READ_ONE_FILE)
        with self.assertRaises(TypeError):
            ACTIONS[Operation.READ] = read
        with self.assertRaises(FrozenInstanceError):
            read.permission = None
        for unknown in ("read", "write", None, [], {}):
            with self.assertRaises(ValueError):
                lookup(unknown)

    def test_only_matching_read_receipts_verify(self):
        from wayne.actions.registry import lookup

        spec = lookup(Operation.READ)
        target = "Falcon/alu.py"
        self.assertTrue(spec.verify(target, spec.simulate(target)))
        for invalid in (None, True, target, {"target": target}, spec.simulate("Other/alu.py")):
            self.assertFalse(spec.verify(target, invalid))

    def test_verification_failure_consumes_approval(self):
        from unittest.mock import Mock, patch
        from wayne.actions.registry import lookup, SimulatedRead

        simulate = Mock(return_value=SimulatedRead("Other/alu.py"))
        spec = replace(lookup(Operation.READ), simulate=simulate)
        session = Simulation()
        with patch("wayne.actions.proposal.lookup", return_value=spec):
            proposal = session.propose(Operation.READ, "Falcon/alu.py")
            self.assertIs(session.decide(proposal).outcome, Outcome.DENIED)
            simulate.assert_not_called()
            proposal = session.propose(Operation.READ, "Falcon/alu.py")
            self.assertIs(session.decide(proposal, approved=True).outcome, Outcome.UNVERIFIED)
            self.assertIs(session.decide(proposal, approved=True).outcome, Outcome.INVALID)
            simulate.assert_called_once_with("Falcon/alu.py")
