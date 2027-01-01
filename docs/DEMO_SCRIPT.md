# Demo script: one presenter, five minutes

The app carries the talk. Press **→** for the next step. The screen shows one title and one simple sentence; the notes window
shows what to say, the time, and answers to likely questions. The planned time is 5 minutes 6 seconds.

## The day before

1. `python -m jewelinspect demo start --check` on the laptop you will use. Every line must say OK. It also runs each sample once
   and records the production line once, as a safety net. The first time this takes a few minutes.
2. Play `docs/demo/guided_demo.webm` once, so you know it opens (it also plays in the browser).
3. Go through the rehearsal checklist at the end of this page.

## Five minutes before

1. Close other programs, plug in the charger, switch off the power-saving mode, connect the projector (extended screen, not a mirrored one).
2. `python -m jewelinspect demo start`. It checks everything and opens the **Guided demo** page.
3. Press **Open notes** and keep that window on your own screen. Put the other one on the projector and press `F` for full screen.
4. Press `P` if the room is bright or the text looks small. That is projector mode.
5. Press **Start the demo**. The clock starts now.

## The steps

"Read" means: read it from the screen. The answers are worked out live, so never say a result before it is there.

| Time | Press | On the screen | Say | AIML idea |
|---|---|---|---|---|
| 0:00 | Start the demo | The ring film | "A ring like this has 13 stones, and every one has to be checked. People get tired. Our system compares each stone with the design. All photos here are made by computer." | The problem: visual inspection |
| 0:25 | → | The seven steps | "One model cannot do everything, so we built seven small steps." | A pipeline of models |
| 0:40 | → | A ring without a defect is inspected live | "This runs live on the laptop, without the internet." Read the decision. | Inference on a CPU |
| 1:00 | → seven times | One step each, about 8 seconds per step | Read the one sentence at the bottom. Nothing more. | Preprocessing, transfer learning, registration, one-class learning, classifier fusion, decision rules |
| 1:56 | → | The centre stone is missing | Read the decision and the name of the seat. "The centre stone matters most, so this is critical." | Object detection, severity rules |
| 2:26 | → | One small stone is missing | "Two models look at the same seat. When they disagree, the system does not guess." | Model uncertainty |
| 2:51 | → | Decide twice | "The rules run twice. If the doubt changes the answer, a person has to look." | Uncertainty that matters for the decision |
| 3:16 | →, then `A` | The review queue | "Now I am that person. We keep both answers." `A` accepts the suggestion. | Human in the loop |
| 3:41 | → | Which seat fails most often | "One defect is an accident. The same seat again and again points to a worn tool. This history is simulated." | Analytics |
| 3:56 | → | The production line | "This is a simulation, but every piece is really inspected. The test at each seat names the one that fails too often." | Statistical process control |
| 4:26 | → | What we measured | Read one or two numbers. "These are validation results on computer-made images, not real-world accuracy." | Honest evaluation |
| 4:46 | → | What it cannot do yet | "It has only seen computer-made pictures. Too many defective pieces still pass. Real photos are the next step." | Limitations and future work |
| 5:06 | → | Thank you | "Ask for any sample. The keys 1 to 9 run one live." | Questions |

The line in the simulator starts by itself in the background while you explain the seven steps, so its alert is normally there
when you arrive. If it is not, the app shows a **recorded run** after 8 seconds, with a yellow label. Say: "The live line is still
working, so this is the same line, recorded on this laptop."

## Keys

| Key | What it does |
|---|---|
| → or Page Down | next step (a presentation clicker works too) |
| ← or Page Up | one step back |
| 1 to 9 | run that sample live, for a question |
| A, O | in the review queue: accept the suggestion, or choose another answer |
| F, P | full screen, projector mode |
| R, twice | start the tour again from the first step |
| Esc | leave the tour; every screen still works by itself |

## If you have less time

- **Three minutes:** go through the seven steps quickly, about three seconds each, and skip the analytics step.
- **One minute:** press `3` on the Inspect screen and explain only "Decide twice". It is the strongest idea of the project.

## If something goes wrong (30 seconds each)

| What you see | What to do |
|---|---|
| A result takes long | Keep talking about the step. After 12 seconds the tour lets you go on. |
| A badge says an earlier run is shown | The live run failed and the app shows a real run kept from before. Say so, and go on. |
| No alert from the line yet | Explain the chart for 8 seconds. Then the recorded run appears, with a yellow label. Say that it is recorded. |
| The review queue is empty | You accepted the ring already, or went back. Press →. |
| The page is white or stuck | Press F5. If that does not help, press Ctrl+C in the terminal and run `demo start` again, about half a minute. |
| The projector cuts the picture off | Press `P`, or Ctrl and minus. |
| The laptop or the app does not work at all | Play `docs/demo/guided_demo.webm` and talk over it. Say that it is a recording. |
| The web app cannot be used, but Python works | `streamlit run app/Home.py`, see `docs/DEMO_SCRIPT_STREAMLIT.md`. |

## Questions you should expect

- **Why not only YOLO?** It returns boxes. It does not know how many stones the design has, or which seat a box belongs to.
- **Why macro-F1 and not accuracy?** Almost all stones are fine, so a model that always says "ok" would have high accuracy.
- **What does it get wrong?** Press `7`, the scratch, and read what the screen says.
- **Why does the line also name seat H07?** That is a false alarm. We test every seat after every piece, so chance alone can trigger one.
  A stricter test would have fewer false alarms, but would find the real fault later.
- **Is it real data?** No, all pictures are computer-made. We have the tools to collect real photos, but no real photos yet.
- **Where are the final test results?** Research, tab Results, shows for each experiment whether it was measured.

More answers are in `docs/VIVA_NOTES.md`.

## Rehearsal checklist

- [ ] `demo start --check` says OK on every line, on the demo laptop, with Wi-Fi off
- [ ] Talked through the whole tour three times, aloud, with the clock (target: 4:30 to 5:30)
- [ ] Once with the real projector: text readable from the last row, notes window on the laptop only
- [ ] Once with a clicker, if you will use one
- [ ] Explained each of the seven steps without looking at the notes
- [ ] Answered the six questions above aloud
- [ ] Tried one failure: stopped the app in the middle and started it again
- [ ] Played the recording from the file on the laptop, and from a USB stick
- [ ] Charger, display adapter and USB stick in the bag
