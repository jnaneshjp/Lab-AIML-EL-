# Limitations

What the system cannot do yet. The Research screen shows this file, so keep the form: a heading, one paragraph, and a line
that starts with "Next:". Numbers do not belong here; the screen reads them from `results/`.

## Only computer-made pictures

Every model was trained and tested on pictures from our own generator. Real stones reflect and refract light in ways it only
imitates, so none of our numbers says how the system would do in a workshop.

Next: photograph real pieces with the capture tray, label them, and measure the gap (experiment E8).

## Too many defective pieces still pass

We wanted almost no defective piece to slip through. On the validation pictures the system does not reach that target, even
with the strictest setting we tried.

Next: improve the weak classes first, then calibrate again on validation.

## Bent prongs and scratches are weak

They are rare and very small, so the models saw few examples. In the short CPU training the detector learned neither of them,
and the fused classifier recognises no bent prong on validation.

Next: make more examples of these classes and train the detector longer on a GPU.

## Many pieces go to a person

When a doubt would change the decision, the piece goes to the review queue. That is safe, but it costs time.

Next: fewer doubts through better models. Lowering the threshold would only hide them.

## The final test is still open

The results on this screen come from the validation pictures, which also helped us choose the settings. Experiments E1 to E9
on untouched test pictures are listed in the Results tab, each with its status.

Next: run the experiments once and report what they show.

## Some things a photo cannot show

One still picture cannot prove that a stone is loose, and two designs with the same outline can be mistaken for each other.
The person chooses the design.

Next: a second photo after a light touch test, and a code on the tray that names the design.
