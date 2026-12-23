import unittest
from app.workflow import can_transition, ready_to_close, prioritized

class WorkflowTests(unittest.TestCase):
    def test_valid_start(self): self.assertTrue(can_transition("todo","coding"))
    def test_no_skip(self): self.assertFalse(can_transition("todo","done"))
    def test_rework(self): self.assertTrue(can_transition("testing","coding"))
    def test_done_terminal(self): self.assertFalse(can_transition("done","coding"))
    def test_all_pass(self): self.assertTrue(ready_to_close(["PASS","PASS"],True))
    def test_failed_case(self): self.assertFalse(ready_to_close(["PASS","FAIL"],True))
    def test_unrun_case(self): self.assertFalse(ready_to_close(["PASS",None],True))
    def test_no_cases(self): self.assertFalse(ready_to_close([],True))
    def test_missing_notes(self): self.assertFalse(ready_to_close(["PASS"],False))
    def test_ordering(self):
        self.assertEqual([x["id"] for x in prioritized([{"id":4,"priority":1},{"id":3,"priority":2},{"id":2,"priority":1}])],[2,4,3])
