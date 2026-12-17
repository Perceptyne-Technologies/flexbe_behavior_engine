"""Declared types: state parameter hints checked at construction, key_types checked on userdata read/write."""
import unittest
from typing import Optional

from flexbe_core.core.exceptions import UserDataError
from flexbe_core.core.state import State
from flexbe_core.core.type_check import matches
from flexbe_core.core.user_data import UserData


class Typed(State):
    """Typed."""

    def __init__(self, timeout: float = 1.0, count: int = 0, names: list[str] = (), frame: Optional[str] = None,
                 untyped=None):
        """Init."""
        super().__init__(outcomes=['done'], input_keys=['slot_index'], output_keys=['slot', 'frame', 'score'],
                         key_types={'slot_index': int, 'slot': int, 'frame': str})


class TestMatches(unittest.TestCase):
    """TestMatches."""

    def test_matches(self):
        """Test matches."""
        cases = [(1, float, True), (1.5, float, True), (True, float, False), (1, int, True), (1.0, int, False),
                 (True, int, False), (True, bool, True), ('a', str, True), (1, str, False),
                 ([1, 2.5], list[float], True), ([1, 'a'], list[float], False), ((1, 2), list[float], False),
                 (None, Optional[str], True), ('x', Optional[str], True), (3, Optional[str], False),
                 (3, int | str, True), ({'a': 1}, dict[str, int], True), ({'a': 'b'}, dict[str, int], False),
                 ((1, 2.0), tuple[int, float], True), ((1,), tuple[int, float], False), (object(), object, True)]
        for value, tp, expected in cases:
            self.assertEqual(matches(value, tp), expected, f'{value!r} vs {tp}')


class TestParameters(unittest.TestCase):
    """TestParameters."""

    def test_good_arguments(self):
        """Test good arguments."""
        Typed(timeout=2, count=3, names=['a'], frame=None, untyped=object())
        Typed(2.5, 1)
        Typed()  # defaults are not checked

    def test_bad_arguments_fail_at_construction(self):
        """Test bad arguments fail at construction."""
        for kwargs, message in [({'timeout': '10'}, "parameter 'timeout' must be float, got '10' (str)"),
                                ({'count': 2.0}, "parameter 'count' must be int, got 2.0 (float)"),
                                ({'names': ['a', 1]}, "parameter 'names' must be list[str]"),
                                ({'frame': 5}, "parameter 'frame' must be Optional[str]")]:
            with self.assertRaises(TypeError) as err:
                Typed(**kwargs)
            self.assertIn(message, str(err.exception))
            self.assertIn('Typed:', str(err.exception))

    def test_type_error_reported_when_init_fails_on_the_bad_value(self):
        """A bad value that breaks __init__ itself is reported as the type error, chained to what it broke."""

        class Casting(State):
            """Casts its parameter."""

            def __init__(self, timeout: float = 1.0):
                """Initialize."""
                super().__init__(outcomes=['done'])
                self.timeout = float(timeout)

        with self.assertRaisesRegex(TypeError, "parameter 'timeout' must be float, got 'ten'") as err:
            Casting(timeout='ten')
        self.assertIsInstance(err.exception.__cause__, ValueError)

        class Probe(State):
            """Stops construction the way FlexBE's web UI probe does."""

            def __init__(self, timeout: float = 1.0):
                """Initialize."""
                raise NotImplementedError

        with self.assertRaises(NotImplementedError):
            Probe('timeout')  # placeholder arguments: not type-checked

    def test_positional_argument_checked(self):
        """Test positional argument checked."""
        with self.assertRaises(TypeError):
            Typed('slow')


class TestKeyTypes(unittest.TestCase):
    """TestKeyTypes."""

    def test_declaration_errors(self):
        """Test declaration errors."""
        State(outcomes=['done'], output_keys=['a'], key_types={'b': int})  # a key used only in some configurations
        with self.assertRaisesRegex(TypeError, 'must be a dict'):
            State(outcomes=['done'], output_keys=['a'], key_types=['a'])
        with self.assertRaisesRegex(TypeError, 'must be a type'):
            State(outcomes=['done'], output_keys=['a'], key_types={'a': 'int'})

    def test_lists_still_work(self):
        """Test lists still work."""
        state = State(outcomes=['done'], input_keys=['a'], output_keys=['b'])
        self.assertEqual(state.key_types, {})
        self.assertEqual(state.input_keys, ['a'])

    def test_write_and_read(self):
        """Test write and read."""
        state = Typed()
        shared = {'slot_index': 2}
        with UserData(reference=shared, input_keys=state.input_keys, output_keys=state.output_keys,
                      key_types=state.key_types) as ud:
            self.assertEqual(ud.slot_index, 2)
            ud.slot = 3
            ud.frame = 'tray_slot_3'
            ud.score = 'anything'  # untyped key
        self.assertEqual(shared['slot'], 3)
        with UserData(reference=shared, output_keys=state.output_keys, key_types=state.key_types) as ud:
            with self.assertRaisesRegex(UserDataError, r"'slot' written as 2.5 \(float\), but it is declared int"):
                ud.slot = 2.5
        self.assertEqual(shared['slot'], 3)  # the bad value never reached the shared userdata

    def test_bad_read_names_the_remapped_key(self):
        """Test bad read names the remapped key."""
        state = Typed()
        with UserData(reference={'iteration': 'two'}, input_keys=state.input_keys, output_keys=state.output_keys,
                      remap={'slot_index': 'iteration'}, key_types=state.key_types) as ud:
            with self.assertRaisesRegex(UserDataError, r"'slot_index' \(mapped to 'iteration'\) read as 'two' \(str\)"):
                ud.slot_index


if __name__ == '__main__':
    unittest.main()


class TestKeyTypesInStateMachine(unittest.TestCase):
    """key_types are checked when a state runs inside a state machine (remapped through the container)."""

    def setUp(self):
        """Start a ROS context and FlexBE core."""
        import rclpy
        from flexbe_core import initialize_flexbe_core
        self.context = rclpy.context.Context()
        rclpy.init(context=self.context)
        self.node = rclpy.create_node('type_check_test', context=self.context)
        initialize_flexbe_core(self.node)

    def tearDown(self):
        """Stop ROS."""
        import rclpy
        from flexbe_core.proxy import shutdown_proxies
        shutdown_proxies()
        self.node.destroy_node()
        rclpy.shutdown(context=self.context)

    def _machine(self, written):
        """A writer (untyped) followed by a reader that declares its input key int."""
        from flexbe_core import EventState, OperatableStateMachine

        class Writer(EventState):
            """Writes a value without declaring its type."""

            def __init__(self):
                """Initialize."""
                super().__init__(outcomes=['done'], output_keys=['out'])

            def execute(self, userdata):
                """Write."""
                userdata.out = written
                return 'done'

        class Reader(EventState):
            """Reads an int."""

            def __init__(self):
                """Initialize."""
                super().__init__(outcomes=['done'], input_keys=['slot_index'], key_types={'slot_index': int})
                self.value = None

            def execute(self, userdata):
                """Read."""
                self.value = userdata.slot_index
                return 'done'

        sm = OperatableStateMachine(outcomes=['done'])
        sm.set_name('typed')
        with sm:
            OperatableStateMachine.add('writer', Writer(), transitions={'done': 'reader'}, autonomy={'done': 0},
                                       remapping={'out': 'iteration'})
            OperatableStateMachine.add('reader', Reader(), transitions={'done': 'done'}, autonomy={'done': 0},
                                       remapping={'slot_index': 'iteration'})
        return sm

    def test_good_value_passes(self):
        """An int arrives as an int."""
        sm = self._machine(3)
        sm.execute(None)
        sm.execute(None)
        self.assertEqual(sm['reader'].value, 3)

    def test_bad_value_is_refused_when_read(self):
        """A str where an int is declared never reaches the reader."""
        sm = self._machine('3')
        sm.execute(None)
        with self.assertRaisesRegex(UserDataError, r"'slot_index' \(mapped to 'iteration'\) read as '3' \(str\)"):
            sm.execute(None)
        self.assertIsNone(sm['reader'].value)
