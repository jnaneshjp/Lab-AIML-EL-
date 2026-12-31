# Demo flow for one presenter (draft)

Five minutes, one person, one laptop. Every step shows one screen, one action and one AIML idea.
This is the draft to correct before the guided tour is built (phase U6). `docs/DEMO_SCRIPT.md` stays valid for the
Streamlit app until then.

**The story in one sentence:** a ring has a stone missing. The system finds it, says which seat it is, explains why, and
admits when it is not sure.

Before you start: `python -m jewelinspect serve`, wait half a minute while the models load, open the first page. Projector
mode is the screen icon in the bar of the working screens. Say once that all pictures are computer-made (synthetic) and that
the film is a 3D illustration. Read numbers from the screen, never from memory.

| # | Time | Screen and action | What to say | AIML idea | Rubric |
|---|---|---|---|---|---|
| 1 | 0:40 | **Opening page.** Scroll slowly: the stones fly in, one seat stays empty, the ring of light finds it. Go on to the seven AI ideas. | "A ring like this has 13 stones. Checking each one by eye is slow and people get tired. Our system compares every stone with the design, in seven steps." | Problem statement; a pipeline of several models instead of one | Introduction |
| 2 | 1:20 | **Inspect a ring**, press `1` (defect-free). It passes. Press `←` to walk back through the steps, or click them. | One sentence per step (table below). | Preprocessing, transfer learning, registration, one-class learning, classifier fusion | 1, 2 and 3 |
| 3 | 0:40 | Press `2` (missing centre stone). Open **Compare with design** and drag the slider. | "Twelve of thirteen stones. It names the empty seat, C01. A missing centre stone is critical, so the piece goes to rework." | Object detection with a class for empty seats; severity rules | 4a |
| 4 | 0:50 | Press `3` (missing accent stone). Point at H05, then at **Decide twice**. | "The detector sees a stone. The classifier says the seat is empty. If the doubt is real the answer is rework, if not it is pass. The answers differ, so the machine asks a person." | Two models disagreeing; decision-relevant uncertainty; human in the loop | 3 and 4a |
| 5 | 0:30 | **Send to review**, then **Open in queue**, write your name, press `O`, then `2` for rework. | "The person decides, and we keep both answers. The override rate shows how often the machine needs help." | Human in the loop, feedback data | 4b |
| 6 | 0:30 | **Simulator**, press **Start the line** and leave the settings as they are. Say "simulation". The chart signals after about 15 pieces, the slot alert comes at piece 23, which took 40 seconds in our test, so start it before you explain. | "One loose setting tool damages the same seat again and again. The control chart notices that the line got worse, and a test at each slot names the slot." | Statistical process control (p-chart, 3 sigma) | 4b |
| 7 | 0:30 | **Research**, results and limitations. *(screen: U5)* | "We trained on synthetic images, so this is not real-world accuracy. Bent prongs and scratches are still weak, because we had few examples. Real photos are the next step." | Honest evaluation: validation against test, macro-F1, escape rate, domain gap | 4a |

## Step 2 in detail: one sentence for each stage

The same sentences are on the screen, so there is nothing to memorise.

| Stage | Say | If the examiner asks "why this one?" |
|---|---|---|
| Quality | "First check whether the photo can be trusted." | A bad photo can hide a defect. We flag it instead of deleting it. |
| Preprocess | "Remove the colour of the lamp, then bring out the detail." (drag the slider) | Gray-world keeps stone colours comparable. CLAHE works on lightness only, so the hue does not change. |
| Detect | "A neural network finds the stones and the empty seats." | YOLO26n, pretrained and fine-tuned. It is small enough for a laptop. YOLO11n scored almost the same on validation; we kept the model we had planned and report both. |
| Align | "Lay the design drawing over the photo, so every seat has a name." | Two methods compete and the best fit wins. The bars show that this fails less often than either method alone. |
| Anomaly | "Learn what good metal looks like, and flag what looks different." | PatchCore needs only good pieces. Surface damage is too rare and too varied for a normal classifier. |
| Verify | "Compare every stone with its own place in the design." | We compared logistic regression, SVM, random forest, gradient boosting and a CNN. The fusion has the best macro-F1. |
| Decide | "The machine decides alone only when the doubt does not matter." | The rules run twice, once with the uncertain findings and once without them. |

## Likely questions

- **Why not only YOLO?** It returns boxes. It does not know how many stones the design has, which seat a box belongs to, or
  whether the colour is right.
- **Why macro-F1 and not accuracy?** Almost all stones are fine, so a model that always says "ok" would have high accuracy.
- **What does it get wrong?** Press `7` (scratch) on Inspect. The app itself says that it did not find the scratch.
- **Is it ready for a shop?** No. It has seen only synthetic pictures, and it still lets more defective pieces pass on
  validation than our target allows. The number is on the Decide step.

## If something goes wrong

- *The first inspection is slow:* the models are still loading. Explain the seven steps on Home meanwhile.
- *A result looks different from this page:* read what the screen says. It is computed live.
- *The app stops:* start `python -m jewelinspect serve` again. The address of an unsaved result no longer works; press the
  number of the sample again.
