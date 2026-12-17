# FlexBE Behavior Engine

FlexBE is a high-level behavior engine coordinating the capabilities of a robot in order to solve complex tasks.
Behaviors are modeled as hierarchical state machines (HFSM) where states correspond to active actions
and transitions describe the reaction to outcomes.

The main advantage of FlexBE over similar approaches is the good operator integration and an intuitive user interface.
Besides executing behaviors in full autonomy, the operator can restrict execution of certain transitions or trigger them manually.
Furthermore, FlexBE supports modifying the whole structure of a behavior during its execution without restarting it.
The user interface features a runtime control interface as well as a graphical editor for state machines.

Please refer to the FlexBE Homepage ([flexbe.github.io](http://flexbe.github.io)) for further information, tutorials, application examples, and much more.

You may also want to check out the quick start tutorial demonstrations at [FlexBE Turtlesim Demo](https://github.com/FlexBE/flexbe_turtlesim_demo).

[![FlexBE CI](https://github.com/FlexBE/flexbe_behavior_engine/actions/workflows/flexbe_ci.yml/badge.svg)](https://github.com/FlexBE/flexbe_behavior_engine/actions/workflows/flexbe_ci.yml)

Jazzy [![Jazzy ROS Build Status](https://build.ros2.org/buildStatus/icon?job=Jdev__flexbe_behavior_engine__ubuntu_noble_amd64)](https://build.ros2.org/job/Jdev__flexbe_behavior_engine__ubuntu_noble_amd64/)

Kilted [![Kilted ROS Build Status](https://build.ros2.org/buildStatus/icon?job=Kdev__flexbe_behavior_engine__ubuntu_noble_amd64)](https://build.ros2.org/job/Kdev__flexbe_behavior_engine__ubuntu_noble_amd64/)

Rolling [![Rolling ROS Build Status](https://build.ros2.org/buildStatus/icon?job=Rdev__flexbe_behavior_engine__ubuntu_noble_amd64)](https://build.ros2.org/job/Rdev__flexbe_behavior_engine__ubuntu_noble_amd64/)

> Note: This version 4+ breaks compatibility with the FlexBE App.  You must use the FlexBE WebUI [flexbe_webui](https://github.com/FlexBE/flexbe_webui.git) now.


## Changes in this fork

This is Perceptyne's fork of FlexBE, used as the onboard engine for Orcha (the workflow builder in the
`pr_ws` robot workspace, which compiles workflows into FlexBE behaviors). Branch
`perceptyne` (with `dev/flexbe_optimization` merged in) carries the commits below on top of upstream `ros2-devel` at `0e9c0ae`
("Force flake8 to use single process in xdist setup", upstream 4.1.4). Everything else in this README is
upstream's.

| Change | Commits | Main files |
|---|---|---|
| [Declared types: parameter hints and `key_types`](#declared-types-parameter-hints-and-key_types) | `935648b`, `39b5f9b` (merged in `8e70a2a`) | `flexbe_core/core/type_check.py`, `state.py`, `user_data.py` |
| [Start at a given state: `start_state`](#start-at-a-given-state-start_state) | `cf4ad60` | `lockable_state_machine.py`, `flexbe_onboard.py`, `flexbe_msgs` |
| [Run ids: `execution_id`](#run-ids-execution_id) | `9bc487f` | `flexbe_msgs`, `flexbe_onboard.py`, `logger.py`, `behavior_action_server.py` |
| [Final userdata kept after a behavior ends](#final-userdata-kept-after-a-behavior-ends) | `c03e68a`, `9ec106d` | `flexbe_onboard.py` |
| [Event-driven ticking and ConcurrencyContainer fix](#event-driven-ticking-and-concurrencycontainer-fix) | `09bfdf2` | `flexbe_core/wake.py`, `ros_state_machine.py`, `concurrency_container.py`, `proxy_action_client.py` |
| [Behavior imports kept between runs](#behavior-imports-kept-between-runs) | `58a4a20` (and `c03e68a`) | `flexbe_onboard.py`, `behavior_onboard.launch.py` |
| [Command endpoints kept between behaviors](#command-endpoints-kept-between-behaviors) | `62785ad` | `flexbe_onboard.py` |
| [Action server waits instead of polling](#action-server-waits-instead-of-polling) | `3f4669b` | `behavior_action_server.py` |
| [Preempt fixes](#preempt-fixes) | `f9f5c5f`, `52b5146` | `preemptable_state.py`, `operatable_state_machine.py`, `concurrency_container.py` |
| [BehaviorLibrary re-lookup after a rename](#behaviorlibrary-re-lookup-after-a-rename) | `70816db` | `flexbe_core/behavior_library.py` |

Paths below are relative to this repository; `flexbe_core/core/...` means
`flexbe_core/flexbe_core/core/...`.

> **Compatibility:** `cf4ad60` and `9bc487f` add fields to `flexbe_msgs`. Every package built against
> `flexbe_msgs` must be rebuilt on every machine that talks to the onboard (FlexBE packages, pr_states,
> the FlexBE WebUI, Orcha's backend, `pr_vision_state_check`). On ROS 2 Jazzy a process built with the old
> messages stops receiving these topics instead of failing loudly.

### Declared types: parameter hints and `key_types`

**What.** States declare their types, and FlexBE enforces them:

- **Parameters:** the type hints of a state's `__init__`. A metaclass on `State`
  (`_CheckedConstruction`, `flexbe_core/core/state.py:45`) checks the arguments the state was constructed
  with **after** `__init__` returns, so the `__init__` signature is untouched and tools that inspect it
  (or that stub `EventState.__init__` and stop with `NotImplementedError`, as the web UI does) keep
  working. A mismatch raises `TypeError`, e.g. `MyState: parameter 'slot' must be int, got 2.5 (float)`,
  and the behavior fails to load. If `__init__` itself raises, a wrongly typed argument is reported as the
  `TypeError` (chained to the original error) instead of whatever the bad value broke (`39b5f9b`).
  Only arguments that were passed are checked, not defaults (`check_parameters`,
  `flexbe_core/core/type_check.py:66`).
- **Userdata:** `State` accepts `key_types={'key': type}` next to `input_keys`/`output_keys`
  (`flexbe_core/core/state.py:78`). It is a separate argument because the web UI and flexbe_app parse the
  key lists and can't read a dict there. `UserData` checks a typed key whenever it is read or written
  (`_check_type`, `flexbe_core/core/user_data.py:84`) and raises `UserDataError` naming the key and its
  remapping. Containers pass the state's `key_types` with `getattr`, so states that don't call
  `State.__init__` still work (`state_machine.py:169`, `concurrency_container.py:200`,
  `operatable_state_machine.py:528`).
- **Supported types** (`matches`, `flexbe_core/core/type_check.py:7`): builtins (`float` accepts `int`;
  `int` and `float` reject `bool`), `list`/`set`/`frozenset[X]`, `dict[K, V]`, `tuple[X, Y]` and
  `tuple[X, ...]`, `Optional`/`Union`/`X | None`, `Literal`, `Any`, and classes (`isinstance`). A typing
  construct it doesn't know is not blocked. Hints are resolved once per class and cached; a hint that
  can't be resolved disables the check for that class (`_hints_of`, `type_check.py:55`). A parameter
  without a hint, or a key without a `key_types` entry, is not checked.
- `flexbe_states` typed where Orcha uses them (`39b5f9b`): `WaitState.wait_time: float`,
  `LogState.severity: int`, `OperatorDecisionState.outcomes: list[str]`, `hint`/`suggestion:
  Optional[str]`. `LogState.text` and `CheckConditionState.predicate` stay untyped on purpose (any value
  is logged as `str(text)`; a predicate is a callable or its source text).

**Why.** Types live in the states (pr_states), and Orcha reads them from there to check workflows before
compiling. Without enforcement a type mismatch surfaced as a silent wrong value or a crash deep inside a
state.

**Overhead** (measured for `935648b`): about +1 µs per typed userdata access; state construction
1.7 -> 12.7 µs, once per behavior load.

Tests: `flexbe_core/test/test_type_check.py`.

### Start at a given state: `start_state`

**What.** The `BehaviorExecution` goal and `BehaviorSelection` gain `start_state`, the path of the state
to start at (e.g. `/sub_a/sub_b`); empty keeps the initial state
(`flexbe_msgs/action/BehaviorExecution.action:9`, `flexbe_msgs/msg/BehaviorSelection.msg:4`). The action
server copies it (`flexbe_widget/flexbe_widget/behavior_action_server.py:180`); the onboard sets it as the
switch path after `confirm()`, and an unknown path fails the start
(`flexbe_onboard/flexbe_onboard/flexbe_onboard.py:456`). `LockableStateMachine` now also applies the
switch path in `on_enter` (`flexbe_core/core/lockable_state_machine.py:104`). Before, a machine being
entered applied it in `execute()` and `on_enter` then reset the current state to the initial one, so a
cold start at a path ran from the beginning.

**Why.** Orcha's "Run From" starts a workflow at a chosen subtask.

Tests: `flexbe_core/test/test_core.py` (start at a direct child, a nested state, a container, and a
normal run).

### Run ids (`execution_id`)

Every behavior run has an id, carried on everything the run produces, so a run's statuses and log lines
can be told apart from those of the run before it (`9bc487f`). The behavior checksum `behavior_id` is
the same for every run of an unchanged behavior, so it cannot do this.

| Message | Field |
|---|---|
| `BehaviorExecution` goal (`flexbe/execute_behavior`) | `execution_id`: optional, set by the caller (Orcha sends its `run_<12 hex>` id) |
| `BehaviorSelection` (`flexbe/start_behavior`) | `execution_id`: the action server passes the goal's id on, or generates `flexbe_<12 hex>` |
| `BEStatus` (`flexbe/status`) | `execution_id` of the run the status is about; empty on READY |
| `BehaviorLog` (`flexbe/log`) | `execution_id` of the run that was active when it was logged; empty outside a run |

- **Onboard:** a start request without an id (FlexBE app, `behavior_launcher`, a message on
  `flexbe/start_behavior`) gets `flexbe_<12 hex>` (`flexbe_onboard/flexbe_onboard/flexbe_onboard.py:309`).
  While the run is active, every FlexBE log line in `/rosout` and `~/.ros/log` starts with
  `[<execution_id>] ` (`Logger.set_execution_id`, `flexbe_core/flexbe_core/logger.py:145`), so
  `grep run_0123456789ab ~/.ros/log/latest/*` finds one run's lines. `Behavior.execution_id` holds the id
  of the run executing it.
- **Action server:** matches `flexbe/status` to its goal by `execution_id` instead of the code checksum
  (`flexbe_widget/flexbe_widget/behavior_action_server.py:179`), so a late status of an earlier run of the
  same behavior is not taken for the new run.
- **Behavior switch** (FlexBE app only): the old run keeps the logger's id until it ends; the new run's
  lines are tagged from then on, its statuses from the start.
- **Compatibility:** changes `flexbe_msgs` (see the note above).

### Final userdata kept after a behavior ends

**What.** When a behavior ends, the onboard snapshots its userdata and serves it from the
`get_user_data` service until the next behavior starts, with the behavior name reported as
`<name> (finished)` (`_snapshot_final_userdata`, `flexbe_onboard/flexbe_onboard/flexbe_onboard.py:535`;
`_userdata_callback`, `:544`). `c03e68a` added the snapshot, moved the per-value dump of `get_user_data`
to debug level (Orcha polls it) and made userdata reads iterate over `list()` snapshots, because the
behavior thread writes concurrently (`_collect_userdata`, `:578`). `9ec106d` fixed the snapshot, which
was never taken: it read `be._state_machine` after `execute()` had set it to `None`. It now keeps a
reference before executing and takes the snapshot as soon as `execute()` returns, before FINISHED is
published (`:485`), and in the `finally` block if the behavior raised (`:504`).

**Why.** Orcha's blackboard view shows a run's final values after it ends; a client that asks on
FINISHED must get them.

Tests: `flexbe_onboard/test/test_onboard.py`.

### Event-driven ticking and ConcurrencyContainer fix

**What** (`09bfdf2`):

- **Event-driven tick** (`flexbe_core/flexbe_core/wake.py`): proxy result callbacks (action result or
  rejection, service response) wake the behavior thread for the state that sent the request
  (`wake.notify`, `wake.py:78`; called from `proxy_action_client.py:353` and `proxy_service_caller.py:268`).
  Messages on `flexbe/command/*` and a preempt wake every state (`wake.notify_all`).
  `RosStateMachine.wait` sleeps on that event, still bounded by the state rate, unless `wake.enabled` is
  `False` or sim time is active (`flexbe_core/core/ros_state_machine.py:66`).
- **ConcurrencyContainer:** `target_wakeup_ns` ignores branches that already returned an outcome
  (`flexbe_core/core/concurrency_container.py:74`). Before, a finished branch kept the container's wakeup
  in the past, so it busy-spun (~60% of a core) until the slowest branch finished. Branches with a pending
  wake run even before their own wakeup time (`wake_requested`, `:87`).
- **ProxyActionClient:** an `ActionClient` subclass sets `_lock` before rclpy's `__init__` registers the
  waitable (`flexbe_core/proxy/proxy_action_client.py:45`). Without it, an executor on another thread could
  call `get_num_entities` on a client without `_lock` and crash the onboard when clients are re-created at
  behavior start.
- **Onboard:** parameter `gil_switch_interval_s` (default `0.001`), applied with `sys.setswitchinterval`,
  so the behavior thread is not starved by the executor thread for Python's default 5 ms
  (`flexbe_onboard/flexbe_onboard/flexbe_onboard.py:182`; `0` keeps Python's default).

**Why.** At 10 Hz this cut state hand-offs from ~100 ms to ~5 ms and stop/cancel latency from ~65 ms
to ~3 ms on Orcha fake-hardware workflows, and removed the busy spin of parallel subtasks.

Tests: `flexbe_core/test/test_event_driven_tick.py` (including the ActionClient race).

### Behavior imports kept between runs

**What.** Onboard parameter `keep_unchanged_imports` (default `True`,
`flexbe_onboard/flexbe_onboard/flexbe_onboard.py:175`). Modules imported while loading a behavior stay
loaded between runs; each one's source stamp (mtime, size) is recorded at import (`_source_stamp`,
`:818`). Before the next behavior is loaded, if any kept module's source changed, all kept modules are
dropped and re-imported (`_release_changed_imports`, `:829`). The temporary behavior module (`tmp_*`) is
always dropped (`_clear_imports`, `:806`). `c03e68a` also made `enable_clear_imports` default to `True`
(`flexbe_onboard/launch/behavior_onboard.launch.py:46`, and the node default at `flexbe_onboard.py:166`),
so edited states and recompiled behaviors are picked up on the next run without restarting FlexBE.

**Why.** Clearing every import made each run re-import all state and message modules, re-create every
proxy client (the message types are new objects) and drop the states' per-process caches, costing tens of
ms per start and leaking the replaced clients.

### Command endpoints kept between behaviors

**What.** Onboard parameter `keep_behavior_endpoints` (default `True`,
`flexbe_onboard/flexbe_onboard/flexbe_onboard.py:132`): the ~14 behavior command publishers and
subscriptions (`_BEHAVIOR_SUBSCRIPTIONS`, `_BEHAVIOR_PUBLISHERS`, `:80`, `:92`) are created once instead
of per behavior. Commands cached between behaviors (for example a late stop of the previous run) are
cleared before the new behavior confirms, so they can't reach it (`:441`).

**Why.** Every DDS participant on the domain keeps native memory for each endpoint it discovers, so memory
grew with every run in the onboard, the mirror, the action server and every client. In a 300-run soak,
growth per 100 runs dropped from 2.2 to 1.3 MB (onboard), 2.4 to 0.6 MB (mirror) and 3.0 to 0.7 MB
(action server).

### Action server waits instead of polling

**What.** `BehaviorActionServer._execute_cb` waited for the end of the behavior by sleeping 10 ms in a
loop. It now waits on an event set by `clean_me()`, the only place `running` turns `False`; the 0.5 s
timeout only bounds how long an rclpy shutdown goes unnoticed
(`flexbe_widget/flexbe_widget/behavior_action_server.py:99`, `:252`) (`3f4669b`).

**Why.** Less CPU per run (0.110 -> 0.038 s of action-server CPU per run, measured on a fake-hardware
workflow).

### Preempt fixes

- **Keep a pending preempt when ROS control is enabled** (`f9f5c5f`).
  `PreemptableState._enable_ros_control` reset the class-wide preempt flag. Control is enabled when an
  operator attaches (Orcha sends `flexbe/command/attach` right after start) and when the mirror requests
  the behavior structure, so a Stop that arrived just before either was erased and the behavior ran on.
  The flag is no longer reset there (`flexbe_core/core/preemptable_state.py:95`); a new behavior still
  starts unpreempted because `PreemptableState.__init__` resets it when the states are built. Tests:
  `flexbe_core/test/test_preempt_before_attach.py`.
- **Preempt while held** (`52b5146`). A state machine or concurrency container whose outcome needs a
  higher autonomy level than the current one publishes an outcome request and waits. While waiting it
  runs none of its states, and only states look at the preempt flag, so a Stop was never seen. Orcha's
  "Stop after subtask" holds subtasks this way, and Stop while holding hung in `stopping`. Both now return
  `preempted` when the flag is set (`flexbe_core/core/operatable_state_machine.py:233`,
  `flexbe_core/core/concurrency_container.py:124`); `on_exit` withdraws the request as before. Without a
  Stop, a held machine keeps waiting. Tests: `flexbe_core/test/test_preempt_while_held.py`.

### BehaviorLibrary re-lookup after a rename

**What.** `BehaviorLibrary.find_behavior` re-read the behavior manifests only for unknown names. It now
also checks that a found entry's source file still exists and, if not, re-reads the manifests once and
looks again (`flexbe_core/flexbe_core/behavior_library.py:146`, `_source_missing` at `:190`). If the
behavior package can't be imported, the check is skipped (`70816db`).

**Why.** When an Orcha recompile renamed a known behavior's file, the action server kept the old path and
every start failed until it was restarted. Cost: `find_behavior` 1.6 -> 5.5 µs per start; the one-off
rescan when stale takes 0.3-0.6 s.

Tests: `flexbe_core/test/test_behavior_library.py`.

### Updating from upstream

Find our commits with `git log --oneline origin/ros2-devel..perceptyne`. To take a newer
upstream: fetch `https://github.com/FlexBE/flexbe_behavior_engine.git` `ros2-devel`, rebase
`perceptyne` onto it, run the tests named above (`colcon test --packages-select flexbe_core
flexbe_onboard flexbe_widget`), push with `--force-with-lease`, and commit the new submodule pin in
`pr_ws`. The pinning workflow is described in `README.md` of `pr_ws`; keep this section's commit list up
to date after a rebase (commit ids change).

## Installation

For released versions, FlexBE is available as `apt install` package `ros-<DISTRO>-flexbe-*`

To build from source, execute the following commands to install FlexBE for ROS 2 systems:

  `cd "ros2_ws"/src`

  `git clone https://github.com/FlexBE/flexbe_behavior_engine.git`

Next, navigate to the "ros2_ws" top-level directory and build FlexBE:

  `colcon build`

## Creating new FlexBE Behavior packages

To begin, create your own repository for behavior development in the `${WORKSPACE_ROOT}/src` folder:

  `ros2 run flexbe_widget create_repo [your_project_name] <meta_package_name> <--non-interactive>`

This will clone a project template (requires internet access) that contains examples and proper package definitions,
and create the ROS 2 package structure and three subfolders.

For example, running

  `ros2 run flexbe_widget create_repo my_project my_flexbe_project`

from the `${WORKSPACE_ROOT}/src` folder will create:
  - `${WORKSPACE_ROOT}/src/my_flexbe_project`
  - `${WORKSPACE_ROOT}/src/my_flexbe_project/my_flexbe_project` - the ROS meta package
  - `${WORKSPACE_ROOT}/src/my_flexbe_project/my_project_flexbe_behaviors`
  - `${WORKSPACE_ROOT}/src/my_flexbe_project/my_project_flexbe_states`

These are intended to contain your custom FlexBE state implementations and HFSM-based behaviors.

This release of the FlexBE Behavior Engine requires version 4.1+ of the FlexBE UI.
This breaks compatibility with the older FlexBE App and now requires use of the FlexBE WebUI tool.

It is recommended to install the FlexBE WebUI user interface:

  [FlexBE WebUI](https://github.com/FlexBE/flexbe_webui.git) - Python-based webserver version


## Usage

Use the following launch file for running the onboard engine:

  `ros2 launch flexbe_onboard behavior_onboard.launch.py`

Use the following launch file for running the operator control station (requires the FlexBE WebUI v4.1+):

  `ros2 launch flexbe_webui flexbe_ocs.launch.py`

During testing is is recommended to start the base nodes and the UI client separately:

  `ros2 launch flexbe_webui flexbe_ocs.launch.py headless:=True`

  `ros2 run flexbe_webui webui_client`

  See the `flexbe_webui` README for more details.


Use the following launch file to run the entire FlexBE system, both onboard and OCS, e.g., for testing on a single computer:

  `ros2 launch flexbe_webui flexbe_full.launch.py`

For running tests use:

  `colcon test --ctest-args --packages-select <flexbe_package>`

## Next Steps

- Do some of the [tutorials](http://flexbe.github.io).
- Visit the [FlexBE GitHub Organization](https://github.com/FlexBE) for additional available states.

- If you are converting an existing system from ROS 1 to ROS 2, we provide a
[ROS 2 Conversion Best Practices Guide](flexbe_states/ros2-conversion-best-practices.md)
to assist in converting any custom FlexBE state implementations.


## Publications

Please use the following publications for reference when using FlexBE:

- Philipp Schillinger, Stefan Kohlbrecher, and Oskar von Stryk, ["Human-Robot Collaborative High-Level Control with Application to Rescue Robotics"](http://dx.doi.org/10.1109/ICRA.2016.7487442), IEEE International Conference on Robotics and Automation (ICRA), Stockholm, Sweden, May 2016.

- Joshua Zutell, David C. Conner and Philipp Schillinger, ["ROS 2-Based Flexible Behavior Engine for Flexible Navigation ,"](http://dx.doi.org/10.1109/SoutheastCon48659.2022.9764047), IEEE SouthEastCon, April 2022.

### Further Publications

Refer to the following publications to get an impression about ways to use FlexBE.
Let us know if you know a paper which should be added to the list.

- Stefan Kohlbrecher et al. ["A Comprehensive Software Framework for Complex Locomotion and Manipulation Tasks Applicable to Different Types of Humanoid Robots."](http://dx.doi.org/10.3389/frobt.2016.00031) Frontiers in Robotics and AI 3 (2016): 31.

- Spyros Maniatopoulos, Philipp Schillinger, Vitchyr Pong, David C. Conner, and Hadas Kress-Gazit, ["Reactive High-level Behavior Synthesis for an Atlas Humanoid Robot"](http://dx.doi.org/10.1109/ICRA.2016.7487613), IEEE International Conference on Robotics and Automation (ICRA), Stockholm, Sweden, May 2016.

- Alberto Romay et al., [“Collaborative autonomy between high-level behaviors and human operators for remote manipulation tasks using different humanoid robots,”](http://dx.doi.org/10.1002/rob.21671) Journal of Field Robotics, September 2016.

- David C. Conner and Justin Willis, ["Flexible Navigation: Finite state machine-based integrated navigation and control for ROS enabled robots,"](http://dx.doi.org/10.1109/SECON.2017.7925266) SoutheastCon 2017.

## Maintainers

- Philipp Schillinger ([@pschillinger](https://github.com/pschillinger), [Contact](http://philserver.bplaced.net/fbe/contact.php))
- David Conner ([@dcconner](https://github.com/dcconner)) [Contact](https://flexbe.readthedocs.io/en/latest/contactinfo.html)
