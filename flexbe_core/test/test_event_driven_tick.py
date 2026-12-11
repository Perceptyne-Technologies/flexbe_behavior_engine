#!/usr/bin/env python
"""Tests for event-driven ticking (flexbe_core.wake) and the concurrency wake-up time of finished branches."""
import threading
import time
import unittest

from flexbe_core import wake
from flexbe_core.core.concurrency_container import ConcurrencyContainer
from flexbe_core.core.ros_state_machine import RosStateMachine


class _Clock:
    ros_time_is_active = False

    def __init__(self):
        self.sleep_calls = []

    @staticmethod
    def now():
        return type('_Now', (), {'nanoseconds': time.monotonic_ns()})()

    def sleep_for(self, duration, context=None):
        self.sleep_calls.append(duration.nanoseconds)


def _sm(clock):
    sm = object.__new__(RosStateMachine)
    sm._node = type('_Node', (), {'get_clock': staticmethod(lambda: clock)})()
    return sm


class TestEventDrivenTick(unittest.TestCase):
    """Event-driven wait and notification bookkeeping."""

    def setUp(self):
        """Reset module state."""
        wake.enabled = True
        wake._event.clear()

    def test_wait_ends_early_on_notify(self):
        """A notification ends the sleep early and marks its owner."""
        clock = _Clock()
        sm = _sm(clock)
        owner = type('_Owner', (), {'_wake_requested': False})()
        threading.Timer(0.02, wake.notify, args=(owner,)).start()
        t0 = time.monotonic()
        sm.wait(time.monotonic_ns() + int(2e9))
        self.assertLess(time.monotonic() - t0, 0.5)
        self.assertTrue(owner._wake_requested)
        self.assertEqual(clock.sleep_calls, [])

    def test_wait_sleeps_full_period_without_notify(self):
        """Without notifications the full period is slept."""
        sm = _sm(_Clock())
        t0 = time.monotonic()
        sm.wait(time.monotonic_ns() + int(0.05e9))
        self.assertGreaterEqual(time.monotonic() - t0, 0.045)

    def test_notify_during_tick_is_not_lost(self):
        """A notification that arrived during a tick makes the next wait return."""
        wake.notify()  # arrives while a tick runs
        sm = _sm(_Clock())
        t0 = time.monotonic()
        sm.wait(time.monotonic_ns() + int(2e9))
        self.assertLess(time.monotonic() - t0, 0.1)

    def test_sim_time_uses_clock_sleep(self):
        """Simulated time keeps the clock-based sleep."""
        clock = _Clock()
        clock.ros_time_is_active = True
        sm = _sm(clock)
        sm.wait(clock.now().nanoseconds + 1000000)
        self.assertEqual(len(clock.sleep_calls), 1)

    def test_notify_all_is_served_by_next_tick_only(self):
        """A wake-all applies to the next tick only."""
        wake.begin_tick()  # serve anything pending from earlier tests
        wake.begin_tick()
        self.assertFalse(wake.wake_all_active)
        wake.notify_all()
        wake.begin_tick()
        self.assertTrue(wake.wake_all_active)
        wake.end_tick()
        self.assertFalse(wake.wake_all_active)
        wake.begin_tick()
        self.assertFalse(wake.wake_all_active)

    def test_disabled_notify_is_noop(self):
        """Disabled event ticking ignores notifications."""
        wake.enabled = False
        owner = type('_Owner', (), {'_wake_requested': False})()
        wake.notify(owner)
        self.assertFalse(owner._wake_requested)
        self.assertFalse(wake._event.is_set())
        wake.enabled = True


class TestConcurrencyWakeup(unittest.TestCase):
    """Concurrency container wake-up time and wake requests."""

    def _cc(self, branches, returned):
        """Build a container stub."""
        cc = object.__new__(ConcurrencyContainer)
        cc._states = [type('_S', (), {'name': n, 'target_wakeup_ns': t, 'wake_requested': w})()
                      for n, t, w in branches]
        cc._returned_outcomes = returned
        return cc

    def test_finished_branch_does_not_set_wakeup(self):
        """Finished branches do not pull the wake-up time into the past."""
        cc = self._cc([('done', 5, False), ('running', 1000, False)], {'done': 'finished'})
        self.assertEqual(cc.target_wakeup_ns, 1000)

    def test_wake_requested_only_for_running_branches(self):
        """Only running branches can request a wake."""
        wake.begin_tick()
        wake.begin_tick()  # no pending wake-all
        cc = self._cc([('done', 5, True), ('running', 1000, False)], {'done': 'finished'})
        self.assertFalse(cc.wake_requested)
        cc = self._cc([('done', 5, False), ('running', 1000, True)], {'done': 'finished'})
        self.assertTrue(cc.wake_requested)


class TestActionClientCreationRace(unittest.TestCase):
    """The proxy's ActionClient has its lock before the node's executor can see it."""

    def test_lock_exists_when_registered(self):
        """add_waitable must never see a client without _lock (rclpy registers it before creating the lock)."""
        import rclpy
        from example_interfaces.action import Fibonacci
        from flexbe_core.proxy.proxy_action_client import ActionClient

        rclpy.init()
        try:
            node = rclpy.create_node('event_tick_race_test')
            seen = []
            original = node.add_waitable

            def add_waitable(waitable):
                seen.append(hasattr(waitable, '_lock'))
                original(waitable)

            node.add_waitable = add_waitable
            client = ActionClient(node, Fibonacci, 'race_test')
            self.assertEqual(seen, [True])
            client.destroy()
            node.destroy_node()
        finally:
            rclpy.try_shutdown()


if __name__ == '__main__':
    unittest.main()
