# C15-R1 · four-digit RH56 replay controls

These are additional simulation controls for the glove controller under C15-flex-touch-1.0, defined before their execution. They are separate from the older C15 tripod study. Use nominal reset, the recorded 899 actions from the four-digit run, world frame, full task predicates and failure ordering in protocol.json. Only the idle test substitutes a repeated first hand command and zero wrist increments. End at the first failure, success, truncation or exhaustion of inputs. Keep incomplete, invalid and failed trials. No new contact or force thresholds.

1. Replay. Recover the supported, edge_grasp, lifted, loaded, clean and withdrawn events in order with no warnings, numerical faults or physical failure, including all six final withdrawal steps. Compare state, return and clocks with the source run.
2. Contact removal. Disable fingertip to sponge collision. Predict no grasp, lift or erasure by the end of the action prefix. Exhaustion alone is neither a physical failure nor a Gymnasium timeout.
3. Slippery. Multiply finger friction by 0.04 (the C15 slippery control). Predict that contact cannot sustain the transfer through withdrawal. Record the first terminating condition. Do not assume that slipping is the first gate.
4. Material sweep. One change at a time, set Young modulus to 90 kPa or 150 kPa around 118 kPa. Test the prediction that minimum width through the first 176 actions increases with stiffness. Keep any early stops and record later outcomes separately.
5. Refine. Repeat the same actions at 2400 Hz, with twice as many solves per action. Check persistence of success and all absolute dynamics gates under refinement. Report any change of outcome. These gates assess task-level robustness and do not establish force convergence.
6. Idle. Require zero coverage until the 955-step timeout, truncated and not terminated.
7. Interface guards. Before nominal replay, try wrong length, NaN, and out-of-range actions. Require ValueError without time advance. In a separate throwaway reset, deliberately corrupt the in-memory simulation clock before stepping. Require a FloatingPointError. Do not count this diagnostic as a trial. Require well-formed reset and step observations, 40 physics ticks per nominal action, no external forcing and no actuator influence on Flex DOFs. On every terminal branch check that another step requires reset.

The mechanism interventions are the contact and friction changes. The two material changes test sensitivity. Outcome criteria apply to single starts and cannot establish generalization.

## Mixed environment check

Use two independent RH56 Gymnasium instances, one slippery and one nominal. Apply the same commands until the slippery episode stops. Require its first failure and full qpos history to match the single-instance slippery control. Retain the terminal observation, reject a post-terminal step, then reset only the stopped instance and reject a NaN action there. Verify the retained observation, unchanged state and clock of the other instance, and its continued match to a separately stepped nominal instance. This tests interleaved independent CPU environments, without a vector autoreset wrapper.
