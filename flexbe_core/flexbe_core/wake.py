#!/usr/bin/env python

# Copyright 2026 Philipp Schillinger, Team ViGIR, Christopher Newport University
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
#    * Redistributions of source code must retain the above copyright
#      notice, this list of conditions and the following disclaimer.
#
#    * Redistributions in binary form must reproduce the above copyright
#      notice, this list of conditions and the following disclaimer in the
#      documentation and/or other materials provided with the distribution.
#
#    * Neither the name of the Philipp Schillinger, Team ViGIR, Christopher Newport University nor the names of its
#      contributors may be used to endorse or promote products derived from
#      this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.

"""
Event-driven ticking of the behavior thread.

States are still executed at their desired rate, but the behavior thread no longer sleeps through
the things states wait for: when an action result (or goal rejection), a service response or a
FlexBE command arrives, the proxy stores it and then calls notify(...) here, which

  * marks the state that sent the request as due (wake_requested), so containers that only run
    branches whose tick is due (ConcurrencyContainer) execute that branch on the next tick, and
  * ends the behavior thread's current sleep (RosStateMachine.wait).

Commands (preempt, pause, transitions, ...) call notify_all(): the next tick treats every active
state as due, so a preempt reaches gated parallel branches at once.

Ordering: callbacks store their data before they signal, and a signal that arrives while a tick
runs makes the next wait return immediately, so no notification is lost.

This module must not import from flexbe_core: the proxies import it while the package initializes.
"""

import threading

# Set False to restore pure rate-based ticking (e.g. for comparison or debugging).
enabled = True

_event = threading.Event()
_local = threading.local()

# notify_all() requests are counted by the callback thread and consumed by the behavior thread at
# the start of each tick (begin_tick), so a request that lands mid-tick is served by the next one.
_wake_all_requested = 0
_wake_all_served = 0
wake_all_active = False


def set_executing_state(state):
    """Record the state whose on_enter/execute/on_exit runs on this thread (None when done)."""
    previous = getattr(_local, 'state', None)
    _local.state = state
    return previous


def executing_state():
    """Return the state currently executing on this thread, if any (owner of new requests)."""
    return getattr(_local, 'state', None)


def notify(owner=None):
    """Wake the behavior thread; mark `owner` as due. Call after the data is stored."""
    if not enabled:
        return
    if owner is not None:
        owner._wake_requested = True
    _event.set()


def notify_all():
    """Wake the behavior thread and treat every active state as due on the next tick."""
    global _wake_all_requested
    if not enabled:
        return
    _wake_all_requested += 1
    _event.set()


def begin_tick():
    """Call at the start of each behavior tick, before executing states."""
    global _wake_all_served, wake_all_active
    requested = _wake_all_requested
    wake_all_active = requested != _wake_all_served
    _wake_all_served = requested


def end_tick():
    """Call after each behavior tick: a wake-all applies to one tick only."""
    global wake_all_active
    wake_all_active = False


def wait(timeout_s):
    """
    Sleep up to timeout_s seconds (wall clock), returning early when notified.

    Returns True if woken by a notification.
    """
    if _event.is_set():
        _event.clear()
        return True
    woken = _event.wait(timeout_s) if timeout_s > 0 else False
    _event.clear()
    return woken
