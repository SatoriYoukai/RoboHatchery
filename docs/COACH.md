# Coach a policy from simulator feedback

A coding agent or a human makes one decision at a time. The simulator supplies
the observations and pass/fail outcomes. The Python module calls no model API.
The language model can stay out of the control loop, even for collecting new
demonstrations.

## Start a session

Use a fresh directory. Run these two commands from the repository after installation.

```bash
python -m robotfoundry.coach --out runs/coach step --level 2 --skill A --count 2 --note "Measure transfer from two pick demonstrations"
python -m robotfoundry.coach --out runs/coach history
```

Read the JSON on stdout. In a level 2 scene, **A is scored only on lifting the
first part**, the controller. Inspect `dev.A.failures` and `dev.A.failed_seeds`.
For the episode details open `runs/coach/round-001/eval-A.json`. Each training
report links to the compressed trajectories, including failed attempts.
An empty `dev` means no model was fitted. The ordinary CLI may print a training
error to stderr in this case. The coach retains the failure report for the next
decision.

The following is one possible continuation. Choose counts and parent from the
actual evidence in your session.

```bash
python -m robotfoundry.coach --out runs/coach step --level 2 --skill A --count 24 --note "Increase pick layout coverage"
python -m robotfoundry.coach --out runs/coach step --level 2 --skill B --parent 2 --count 24 --note "Run pick round 2 on fresh scenes and learn placement"
python -m robotfoundry.coach --out runs/coach step --level 2 --skill AB --count 48 --note "Compare direct imitation and constant actions"
python -m robotfoundry.coach --out runs/coach history
```

| Training command | What acts during collection | What is fitted | Development score |
| --- | --- | --- | --- |
| `--skill A` | Scripted pick | Pick phases 0–3 | First lift only |
| `--skill B --parent N` | Pick from A round N, scripted placement | Placement phases 4–7 from successful episodes. Merge with unchanged A heads | Complete task with `AB` |
| `--skill AB` | Scripted pick and placement | All phases. Fit both the scene-conditioned `joint` regressor and a per-phase `mean` action | Complete task for each |

B uses the selected A on **layouts unseen by A**. A changes the physical
trajectory and can determine whether an episode succeeds and enters training.
For each placement phase, the original layout and clock determine both the
observations and scripted actions. They do not depend on the actual pose
after the lift. The teacher cannot correct a slipped part. At level 2 the
pick and placement phases run again for the battery. The simulator supplies
the phase schedule and rover drive logic.
Inspect `train.training_rows` and `train.rows_by_phase` to check how many
labels each fit used. The full traces contain more than the selected rows.
This is a way to test reuse and phase-wise fusion. The coach does not invent
new action labels. To try an architecture outside the built-in choices,
implement it in [policy.py](../robotfoundry/policy.py), expose it through the
trainer and coach, and start a separate session at that code revision.

## Hand off a selected candidate

For example, if round 3 wins, export its complete policy with this command.

```bash
python -m robotfoundry.coach --out runs/coach freeze --round 3 --policy AB --note "Select the best complete policy on development scenes"
```

For a direct baseline select its round with `--policy joint` or `--policy mean`.
The session now rejects further steps. Give the evaluator the matching
`frozen/*.npz` and `frozen/recipe.json`. The evaluator runs the normal evaluation
command separately. Keep the evaluation outputs outside the coach session.
The directory convention is an experiment protocol. It cannot hide local
files from a user with access to the whole machine.

| Purpose | Consecutive seeds |
| --- | --- |
| A collection | Up to 24 starting at 100 |
| B collection | Up to 24 starting at 124 |
| Direct baselines | Up to 48 starting at 100 |
| Every development check | 500–515 |

Repeated rounds at the same level reuse seed prefixes. Counts are per round.
Treat development results as feedback for selection. They can be overfit.
The coach never schedules a held-out run.

## Prompt for a coding agent

> Run one coach step at a time in a fresh output directory. Read the aggregate
> and per-episode development failures before choosing another step. Compare
> picks only with picks and full tasks at the same level with one another.
> Try a stronger A before extending to B if pickups fail. Compare with a direct
> baseline. Specify a selection rule and trial budget. Use one brief public
> objective or measured result in each note. Omit prompts, private reasoning,
> identities, machine paths and credentials. Freeze one complete candidate,
> summarize the evidence and stop before independent evaluation.

Only the note and structured experiment fields enter the recipe. Notes are
public text, so review them before sharing. Keep the code revision and
dependency versions alongside any published recipe. Replay rebuilds each
round and stops on a mismatch in the recorded summary, including failed seeds
and training row counts. It does not compare weights byte for byte.

```bash
python -m robotfoundry.coach --out runs/replay replay examples/coach/recipe.json
```

## First session

An external LLM coach chose four trials in sequence on level 2. The first
failure that changed a decision was a missed controller pick. At seed 500,
the simulator recorded no controller hold contacts and no lift. Fourteen
of the sixteen first picks failed. The coach increased the number of
demonstration layouts before asking the learned picker to handle both parts.

| Round | Collection | Fitted action rows | Success on the same 16 development scenes |
| --- | --- | ---: | --- |
| 1 | A, 2 layouts | 256 | 2/16 first lifts |
| 2 | A, 24 layouts | 3,072 | 16/16 first lifts |
| 3 | B with round 2 A, 24 fresh layouts | 6,432 placement rows | 16/16 complete tasks with merged AB |
| 4 | Full teacher, 48 layouts | 25,152 per fit | 16/16 complete tasks with joint, 0/16 with mean |

**The composed and direct policies tied.** The coach froze round 3 using
the smaller fitted label count as the tiebreaker. The selected A and B
together used 9,504 rows. The discarded two-layout trial cost another 256
rows. Both the selected route and direct baseline used seeds 100–147.
Their episode lengths differ. A stops after the first lift, while B and
the direct baseline run the complete assembly and drive test.

During B collection all 24 episodes succeeded. To verify reuse after replay,
run this command from the source checkout.

```bash
python -m examples.coach.audit runs/replay/round-003 --direct runs/replay/round-004
```

The [audit](../examples/coach/audit.py) checked 6,144 recorded pick actions
against the selected A and compared A with the merged AB on those inputs.
It also refitted placement on the 6,432 successful placement rows and checked
predictions against AB there. All **9,504 fitted rows** in the staged
route matched a subset of the direct teacher data exactly, including
observations, actions, phases and part indices at each seed. In this run,
reusing A changed the collection procedure without adding any new targets
relative to the full teacher. The [recipe](../examples/coach/recipe.json)
lists the decisions, failures and phase counts. A clean local replay on
Windows with Python 3.10.11, NumPy 2.2.6 and MuJoCo 3.3.7 reproduced all
four summaries and produced a byte-identical frozen policy on this machine.

These results describe one simulation and one repeatedly consulted development
split. They establish neither a success-rate advantage over direct imitation
nor a reduction in model API cost. The teacher is scripted, scene coordinates
are supplied and the [policy basis](policy.md) matches the teacher's curve
family. No held-out results entered the selection.
