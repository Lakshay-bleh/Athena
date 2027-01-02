# Hand tracking

After this page you know how a camera picture becomes a grab, and which numbers to change when it goes wrong.

The laptop does this in Python, the phone in Java. Both use the same rules, so both cameras judge a hand alike.

## From picture to 21 points

Both sides use the Hand Landmarker from [MediaPipe](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker), a small model that runs on the device. The model is one file, `hand_landmarker.task`. For each hand it gives 21 points, called landmarks. These are the ones Athena uses:

| Point | Where |
|---|---|
| 0 | Wrist |
| 4 | Tip of the thumb |
| 5, 9, 13, 17 | Knuckles at the bottom of the four fingers |
| 6, 10, 14, 18 | Middle joints of the four fingers |
| 8, 12, 16, 20 | Tips of the four fingers |

It gives them twice: as places in the picture, from 0 to 1, and as "world" points in meters. The shape of the hand is read from the world points, because they don't change with the distance.

A second small model, `face.tflite`, finds the eyes and nose. It runs on every fourth picture while something is carried.

## Finding the hand

`Eyes` in `eyes.py` looks for the hand in each picture:

1. A grainy picture is smoothed (`GRAINY`). In a dim room, dark parts are brightened (`SHADOWS`, only below `LIT`).
2. The whole picture is searched for up to two hands.
3. Nothing found? Four close-up searches look at parts of the picture at the same time, first where the hand was last. One of them turns the picture on its side. They accept weaker finds, and a second, stricter look checks these.
4. While you carry something, only that one hand is followed. This takes half the time.

A laptop that needs more than `Eyes.SLOW` (0.05 seconds) for a picture does less of this.

`Newest` always gives the latest picture, so a slow laptop drops pictures and doesn't lag behind.

`Moving` tells your hand from things that only look like one, such as a fold of cloth or your other hand on the desk. Those keep still.

## Open, fist or pinch

`classify()` in `throw.py` names the shape. The limits below are the usual ones. "Teach my hand" can replace those for a fist and an open hand with your own.

**Fist and open hand.** For each finger except the thumb, it compares two distances from the wrist: to the fingertip and to the middle joint. The finger is out when the tip is more than 1.15 times as far.

| Fingers out | Shape |
|---|---|
| 3 or 4 | `open` |
| 1 or 2 | `between` |
| 0 | `fist` |

That is right while something is carried, but a half-closed hand or one around a mug is called a fist too. So a grab asks for more: `tucked()` in `hand.py` wants the finger tips at their own knuckles, on average at most 0.5 palms away.

**Pinch.** With `"grab": "pinch"` it takes the gap between the tips of thumb and first finger, divided by the length of the palm.

| Gap | Shape |
|---|---|
| Below 0.28 | `fist`, which means "grabbed" |
| 0.28 to 0.42 | `between` |
| Above 0.42 | `open` |

One picture can be wrong, so two of the last three must agree. `Shape` does this for the carry and `Gesture` for the start.

### The start of a throw

`Gesture` goes through these stages:

```mermaid
stateDiagram-v2
  [*] --> show
  show --> ready: open hand
  ready --> grabbed: fist
  grabbed --> thrown: open hand, or 5 pictures without a hand
```

An open hand starts the count of fists again, so fingers that flicker grab nothing. And the fist must be the hand that was open. With two people in the picture, `Moving` follows the hand that closed for a second (`CLOSED`), even when another open hand is easier to see.

`thrown` is only used when there is no floating window. Normally the carry takes over at `grabbed`.

## Where the hand is

`palm()` takes the middle of points 0, 5, 9, 13 and 17. Left and right are swapped, because the camera faces you.

Then `hand.py` turns this into a place on the screen:

| Step | What it does | Numbers |
|---|---|---|
| `Real` | Drops a find that jumped too far to be your hand | More than 0.22 of the picture within 0.3 seconds, at most 4 times in a row |
| `Smooth` | Takes the shake out. It is a [One Euro filter](https://gery.casiez.net/1euro/): calm when the hand is still, quick when it moves. | `calm` 1.3, `quick` 9.0 |
| | Looks a little ahead, to make up for the camera's delay | 0.06 seconds |
| `Follow` | A small movement covers the whole screen. The range slides along with your hand. | 0.5 of the picture's width, 0.42 of its height. On the phone 0.52 and 0.42. |

## Which screen: the score

Both cameras can see the same hand. Each gives it a score, in `score()` in `hand.py`:

```text
score = size × middle × (0.3 + 0.7 × facing²) × (0.85 + 0.3 × face)
```

| Part | Meaning |
|---|---|
| `size` | From the wrist to the middle knuckle, as a part of the picture's long side. A near hand is larger. |
| `middle` | 1 in the middle of the picture, down to 0.6 in a corner |
| `facing` | 1 when the palm or the back of the hand looks straight into the camera, 0 from the side |
| `face` | 1 when your face looks straight here, 0 when it is turned away |

A phone right in front of you sees a hand larger than a webcam at the edge of the desk. So each score is divided by what that camera usually gives. This starts at 0.06 for the laptop and 0.14 for the phone. `learn()` in `carry.py` adjusts it a little at every grab and keeps it in `levels.json`.

## The judge

`Judge` in `carry.py` runs on the laptop and gets the shape and score from both cameras. It answers two questions: who may grab, and who holds the window.

### At the grab

`Judge.grab()` decides whether the hand is really at that screen. A clear fist counts at once. A weak one, or one that both cameras see about as well, waits for the other camera.

| Number | Value | Meaning |
|---|---|---|
| `WEAK` | 0.4 | A score below this, compared with the usual one, is weak |
| `WAIT` | 0.4 s | How long a doubtful grab waits |
| `BRIEF` | 0.15 s | A find younger than this proves nothing yet |
| `FRESH` | 0.5 s | How long a find counts |

### During the carry

`Judge.owner()` says which screen has the window now. It changes only when the other camera is clearly better for a moment. So the window doesn't jump back and forth.

| Number | Value | Meaning |
|---|---|---|
| `BETTER` | 1.15 | The other score must be this many times higher |
| `SURE` | 0.08 s | For this long |
| `LOST` | 0.3 s | After this long without a find, the hand is gone from that camera |
| `LEFT`, `AWAY`, `FAR` | 0.12, 0.5, 1.2 s | How long the other camera waits before it takes over from one that lost the hand. The better it sees the hand, the shorter. |

While both cameras see the hand, an open hand never changes the screen. Otherwise the window could jump at the very moment you let go.

### Letting go

`Judge.opened()` says when an open hand counts.

| Number | Value | Meaning |
|---|---|---|
| `FIST` | 0.15 s | A clear fist lasts at least this long |
| `OPEN` | 0.2 s | After a clear fist, the hand must be open this long |
| `PLAIN` | 0.45 s | Without a clear fist before, this long |
| `RUSH` | 0.8 | Picture widths per second. A faster fist is a blur and can look open, so it doesn't count. |

### Whose hand

`whose.py` lets only the hand that grabbed put the window down, or one that it was given to with a fist bump. It compares left and right, the path of each hand, and when each closed. What it knows is forgotten after the throw. When the right hand is in no picture, a new open hand counts as it after 0.7 seconds, and after 2 at the screen it was grabbed from (`AWAY`, `LEFT_HOME`). This is a safeguard, not a proof of who somebody is. `"same_hand": false` turns it off.

### When nobody sees the hand

The window waits where it is. `Held` in `carry.py` has the limits: `WAIT` is 12 seconds at the laptop and 90 at the phone. `WHOLE`, 200 seconds, is the limit for one carry.

## Light

`too_dark()` in `eyes.py` looks at a few pictures before the sound. If all are dark (`DARK` 32 and `DIM` 80, of 255), a camera phone starts again with its flash. The result is remembered for 20 minutes.

## The phone's side

| Laptop | Phone |
|---|---|
| `classify()` in `throw.py` | `Hand.of()` in `Hand.java` |
| `facing()`, `face()`, `score()` in `hand.py` | The same names in `Hand.java` |
| `Real`, `Smooth`, `Follow` in `hand.py` | Also in `Hand.java` |
| `Eyes` in `eyes.py` | `Sight.java` |
| `Judge` in `carry.py` | `Judge.java`, only for throws between two phones. With a laptop, the phone sends shape, score and place, and the laptop decides. |

If you change one side, change the other. `test_phone_has_the_same_rules` compares their answers on the hands in `tests/hands-test/hands.json`. It needs `javac`, from a Java development kit; without it the test is skipped.

## Change something

1. Write down what you see now. The [diary](fix.md#the-diary) has a `carried` line for each throw, with both scores four times a second.
2. Change one number.
3. Run the tests:

   ```sh
   .venv/bin/python -m unittest tests.test_judge tests.test_whose tests.test_grain
   ```

4. Try it with your real hand, ten times, in both directions. Say in the pull request which devices you used.

A change to how the judge decides needs a test in `test_judge.py`. The tests play made-up hands, so you need no camera to write one. [Your first change](first-change.md) shows the rest.
