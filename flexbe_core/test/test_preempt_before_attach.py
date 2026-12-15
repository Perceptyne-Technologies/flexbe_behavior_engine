#!/usr/bin/env python
"""
A preempt that arrives before the operator attaches must still stop the behavior.

Seen on the robot (Orcha, 14 Dec): the stop was handed to FlexBE at the moment the behavior started, and the
attach that Orcha sends right after the start (operator control) switched on ROS control of every state.
PreemptableState._enable_ros_control used to reset the class-wide preempt flag, so the stop was lost and the
first states ran. The same happened when the mirror's structure request enabled control.
"""
import time
import unittest

from flexbe_core import EventState, initialize_flexbe_core, OperatableStateMachine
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


class TestPreemptBeforeAttach(unittest.TestCase):
    """The preempt flag survives enabling ROS control."""

    def setUp(self):
        """Start a node for FlexBE."""
        self.context = rclpy.context.Context()
        rclpy.init(context=self.context)
        self.executor = MultiThreadedExecutor(context=self.context)
        self.node = rclpy.create_node('preempt_before_attach_test', context=self.context)
        self.executor.add_node(self.node)
        initialize_flexbe_core(self.node)
        RosState._current_execution_time_ns = RosState._node.get_clock().now().nanoseconds

    def tearDown(self):
        """Shut down."""
        PreemptableState.preempt = False
        shutdown_proxies()
        self.node.destroy_node()
        self.executor.shutdown()
        rclpy.shutdown(context=self.context)

    def _build(self):
        step = _Step()
        sm = OperatableStateMachine(outcomes=['done'])
        sm._state_id = 2048
        sm.set_name('top-level')
        with sm:
            OperatableStateMachine.add('step', step, transitions={'done': 'done'}, autonomy={'done': 0})
        return sm, step

    def test_new_states_start_unpreempted(self):
        """Building a behavior clears a preempt left over from an earlier one."""
        PreemptableState.preempt = True
        self._build()
        self.assertFalse(PreemptableState.preempt)

    def test_preempt_survives_attach(self):
        """Preempt, then attach (enable ROS control): the first state must not run."""
        sm, step = self._build()
        PreemptableState.preempt = True       # what PreemptableStateMachine._preempt_cb does
        sm._enable_ros_control()              # what an attach or the mirror's structure request does
        self.assertTrue(PreemptableState.preempt, 'enabling ROS control cleared a pending preempt')
        rclpy.spin_once(self.node, executor=self.executor, timeout_sec=0.05)
        outcome = step.execute(None)          # the preemptable wrapper
        self.assertEqual(outcome, State._preempted_name)
        self.assertEqual(step.count, 0)
        sm._disable_ros_control()

    def test_control_without_preempt_still_runs(self):
        """Enabling ROS control without a preempt leaves states runnable."""
        sm, step = self._build()
        sm._enable_ros_control()
        time.sleep(0.01)
        self.assertFalse(PreemptableState.preempt)
        self.assertEqual(step.execute(None), 'done')
        sm._disable_ros_control()


if __name__ == '__main__':
    unittest.main()
