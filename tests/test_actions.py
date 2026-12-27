from dataclasses import FrozenInstanceError, replace
from unittest import TestCase

from wayne.actions.permissions import Decision, Level, Permission, can_simulate, level_for
from wayne.actions.proposal import Operation, Outcome, Simulation


class ActionTests(TestCase):
    def setUp(self):
        self.session = Simulation()
        self.request = self.session.propose(Operation.READ, "Falcon/src/alu.py")

    def test_preview_and_single_use(self):
        self.assertEqual(self.request.preview(),
                         "Simulation only. Allow one read of Falcon/src/alu.py?")
        result = self.session.decide(self.request, decision=Decision.APPROVE_ONCE)
        self.assertIs(result.proposal, self.request)
        self.assertIs(result.outcome, Outcome.SIMULATED)
        self.assertIs(self.session.decide(self.request, decision=Decision.APPROVE_ONCE).outcome, Outcome.INVALID)

    def test_denial_and_untrusted_input(self):
        self.assertIs(self.session.decide(self.request).outcome, Outcome.DENIED)
        self.assertIs(self.session.decide(self.request, decision=Decision.APPROVE_ONCE).outcome, Outcome.INVALID)
        for value in (True, False, None, 1, "yes", "approve once", {"approved": True}):
            proposal = self.session.propose(Operation.READ, "Falcon/alu.py")
            self.assertIs(self.session.decide(proposal, decision=value).outcome, Outcome.DENIED)

    def test_changed_target_invalidates_decision(self):
        with self.assertRaises(FrozenInstanceError):
            self.request.target = "Other/alu.py"
        changed = replace(self.request, target="Other/alu.py")
        self.assertIs(self.session.decide(changed, decision=Decision.APPROVE_ONCE).outcome, Outcome.INVALID)
        self.assertIs(self.session.decide(self.request, decision=Decision.APPROVE_ONCE).outcome, Outcome.INVALID)

    def test_identical_replacement_and_other_session_cannot_reuse_approval(self):
        self.assertIs(Simulation().decide(self.request, decision=Decision.APPROVE_ONCE).outcome, Outcome.INVALID)
        self.session.propose(self.request.operation, self.request.target)
        self.assertIs(self.session.decide(self.request, decision=Decision.APPROVE_ONCE).outcome, Outcome.INVALID)

    def test_unsupported_operation_or_ambiguous_target(self):
        with self.assertRaises(ValueError):
            self.session.propose("write", self.request.target)
        self.assertIs(self.session.decide(self.request, decision=Decision.APPROVE_ONCE).outcome, Outcome.INVALID)
        for target in ("", "alu.py", "/tmp/x", "A/../B", "A/.", "A/*", "A//x", "A/x\ny"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.session.propose(Operation.READ, target)


class RegistryTests(TestCase):
    def test_registry_is_closed_and_permission_is_derived(self):
        from wayne.actions.registry import ACTIONS, lookup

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
            self.assertIs(session.decide(proposal, decision=Decision.APPROVE_ONCE).outcome, Outcome.UNVERIFIED)
            self.assertIs(session.decide(proposal, decision=Decision.APPROVE_ONCE).outcome, Outcome.INVALID)
            simulate.assert_called_once_with("Falcon/alu.py")


class PermissionTests(TestCase):
    def test_classification_does_not_grant_access(self):
        expected = {
            Permission.READ_ONE_FILE: Level.READ_ONLY,
            Permission.OPEN_APP: Level.INTERACTIVE,
            Permission.EDIT_ONE_FILE: Level.MODIFY,
            Permission.RUN_COMMAND: Level.EXECUTE,
            Permission.DELETE_ONE_FILE: Level.DESTRUCTIVE,
        }
        self.assertEqual(set(expected), set(Permission))
        for permission, level in expected.items():
            self.assertIs(level_for(permission), level)
            self.assertEqual(can_simulate(permission), permission is Permission.READ_ONE_FILE)
        proposal = Simulation().propose(Operation.READ, "Falcon/alu.py")
        self.assertIs(proposal.level, Level.READ_ONLY)

    def test_unknown_permissions_fail_closed(self):
        for value in (None, True, [], {}, "read one project file", Level.READ_ONLY):
            self.assertIs(level_for(value), Level.UNKNOWN)
            self.assertFalse(can_simulate(value))

    def test_permission_change_blocks_pending_and_new_requests(self):
        from unittest.mock import Mock, patch
        from wayne.actions.registry import lookup

        session = Simulation()
        proposal = session.propose(Operation.READ, "Falcon/alu.py")
        blocked = replace(lookup(Operation.READ), permission=Permission.EDIT_ONE_FILE,
                          simulate=Mock())
        with patch("wayne.actions.proposal.lookup", return_value=blocked):
            result = session.decide(proposal, decision=Decision.APPROVE_ONCE)
            self.assertIs(result.outcome, Outcome.DENIED)
            blocked.simulate.assert_not_called()
            with self.assertRaises(PermissionError):
                session.propose(Operation.READ, "Falcon/alu.py")
        self.assertIs(session.decide(proposal, decision=Decision.APPROVE_ONCE).outcome,
                      Outcome.INVALID)


class FictionalReadTests(TestCase):
    def test_missing_file_consumes_approval(self):
        session = Simulation()
        proposal = session.propose(Operation.READ, "Falcon/missing.py")
        result = session.decide(proposal, decision=Decision.APPROVE_ONCE)
        self.assertIs(result.outcome, Outcome.NOT_FOUND)
        self.assertIsNone(result.content)
        self.assertIs(session.decide(proposal, decision=Decision.APPROVE_ONCE).outcome,
                      Outcome.INVALID)

    def test_corrupt_content_for_correct_target_is_withheld(self):
        from unittest.mock import patch
        from wayne.actions.registry import lookup, SimulatedRead

        session = Simulation()
        proposal = session.propose(Operation.READ, "Falcon/src/alu.py")
        bad = replace(lookup(Operation.READ), simulate=lambda target: SimulatedRead(target, "wrong"))
        with patch("wayne.actions.proposal.lookup", return_value=bad):
            result = session.decide(proposal, decision=Decision.APPROVE_ONCE)
        self.assertIs(result.outcome, Outcome.UNVERIFIED)
        self.assertIsNone(result.content)

    def test_faults_consume_approval_and_require_a_fresh_decision(self):
        from unittest.mock import Mock, patch
        from wayne.actions.registry import lookup

        for stage in ("simulate", "verify"):
            with self.subTest(stage=stage):
                session = Simulation()
                target = "Falcon/src/alu.py"
                request = session.propose(Operation.READ, target)
                fault = Mock(side_effect=RuntimeError("private diagnostic"))
                broken = replace(lookup(Operation.READ), **{stage: fault})
                with patch("wayne.actions.proposal.lookup", return_value=broken):
                    result = session.decide(request, decision=Decision.APPROVE_ONCE)
                    self.assertIsNone(result.content)
                    expected = Outcome.FAILED if stage == "simulate" else Outcome.UNVERIFIED
                    self.assertIs(result.outcome, expected)
                    retry = session.decide(request, decision=Decision.APPROVE_ONCE)
                    self.assertIs(retry.outcome, Outcome.INVALID)
                    fault.assert_called_once()
                fresh = session.propose(Operation.READ, target)
                self.assertIs(session.decide(fresh).outcome, Outcome.DENIED)
                fresh = session.propose(Operation.READ, target)
                self.assertIs(session.decide(fresh, decision=Decision.APPROVE_ONCE).outcome,
                              Outcome.SIMULATED)
