#!/usr/bin/env python
"""
A stop must end a container that waits for its outcome to be confirmed.

A state machine or concurrency container whose outcome needs a higher autonomy level than the
current one asks for it (OutcomeRequest) and waits. While it waits it runs none of its states,
and only states looked at the preempt flag, so a stop was never seen: the behavior stayed in
'stopping' (Orcha's "Stop after subtask" holds subtasks this way, 17 Dec).
"""
import unittest

from flexbe_core import ConcurrencyContainer, EventState, initialize_flexbe_core, OperatableStateMachine
from flexbe_core.core import PreemptableState, RosState, State
from flexbe_core.proxy import shutdown_proxies

import rclpy
from rclpy.executors import MultiThreadedExecutor


class _Step(EventState):
    def __init__(self):
        super().__init__(outcomes=['done'])
        self.count = 0

    def execute(self, userdata):
        self.count += 1
        return 'done'


class TestPreemptWhileHeld(unittest.TestCase):
    """Preempt while waiting at an autonomy boundary."""

    def setUp(self):
        """Start a node for FlexBE."""
        self.context = rclpy.context.Context()
        rclpy.init(context=self.context)
        self.executor = MultiThreadedExecutor(context=self.context)
        self.node = rclpy.create_node('preempt_while_held_test', context=self.context)
        self.executor.add_node(self.node)
        initialize_flexbe_core(self.node)
        self.level = OperatableStateMachine.autonomy_level

    def tearDown(self):
        """Shut down."""
        PreemptableState.preempt = False
        OperatableStateMachine.autonomy_level = self.level
        shutdown_proxies()
        self.node.destroy_node()
        self.executor.shutdown()
        rclpy.shutdown(context=self.context)

    def _top(self, inner):
        """`inner` as the first state of a top-level machine; its 'done' needs autonomy Low (1)."""
        top = OperatableStateMachine(outcomes=['done'])
        top._state_id = 4096
        top.set_name('top')
        with top:
            OperatableStateMachine.add('inner', inner, transitions={'done': 'done'}, autonomy={'done': 1})
        top._enable_ros_control()
        OperatableStateMachine.autonomy_level = 1  # Low is not allowed: inner holds once done
        return top

    def _tick(self, top):
        RosState._current_execution_time_ns = self.node.get_clock().now().nanoseconds
        return top.execute(None)

    def _check(self, top, inner):
        self.assertEqual([self._tick(top) for _ in range(3)], [None] * 3)
        self.assertEqual(inner._last_requested_outcome, 'done', 'inner should be waiting for its outcome')
        PreemptableState.preempt = True  # what the top-level machine's preempt callback does
        self.assertEqual(self._tick(top), State._preempted_name)
        self.assertIsNone(inner._last_requested_outcome, 'the outcome request should be withdrawn')

    def test_held_state_machine_is_preempted(self):
        inner = OperatableStateMachine(outcomes=['done'])
        inner._state_id = 4097
        with inner:
            OperatableStateMachine.add('step', _Step(), transitions={'done': 'done'}, autonomy={'done': 0})
        self._check(self._top(inner), inner)

    def test_held_concurrency_container_is_preempted(self):
        cc = ConcurrencyContainer(outcomes=['done'], conditions=[('done', [('left', 'done'), ('right', 'done')])])
        cc._state_id = 4098
        with cc:
            OperatableStateMachine.add('left', _Step(), transitions={'done': 'done'}, autonomy={'done': 0})
            OperatableStateMachine.add('right', _Step(), transitions={'done': 'done'}, autonomy={'done': 0})
        cc['left'].set_rate(1.e16)
        cc['right'].set_rate(1.e16)
        self._check(self._top(cc), cc)

    def test_held_without_a_stop_keeps_waiting(self):
        inner = OperatableStateMachine(outcomes=['done'])
        inner._state_id = 4099
        with inner:
            step = _Step()
            OperatableStateMachine.add('step', step, transitions={'done': 'done'}, autonomy={'done': 0})
        top = self._top(inner)
        self.assertEqual([self._tick(top) for _ in range(5)], [None] * 5)
        self.assertEqual(step.count, 1, 'the held machine must not run its states again')


if __name__ == '__main__':
    unittest.main()
