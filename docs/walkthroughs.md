# Reflection experiments

[Back to Reflection](../README.md) · [Query a video](#when-did-the-picture-and-sound-change-together) · [Fork a simulation](#try-the-first-fork) · [Run the Blood kernel](#run-the-blood-kernel)

Each experiment links to its data, assumptions and instructions for reproducing the result. Run commands from the repository root.

## Can the robot keep moving at the same speed?

[Try the Studio demo](studio.md#robot-demo) to change a measured tool velocity and check the endpoint against real motion. Compare the same moment at four speeds, then inspect where the camera lost track.

## Can two cameras agree on the wrong object?

Yes. In one stereo pair the two lines of sight passed within 0.10 mm, but matched different fish. In a separate test, the camera tracked a robot tool better than assuming it stood still on all 16 new recordings. It still missed by 206 mm in one interval. [Inspect both failures and the independent sensor check](perception.md).

## Did the robot forecast hold up on new videos?

**We found no reason to keep the more complicated forecast.** We froze the rules before opening 40 more [robot pushing videos](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task). Reflection predicted where the visible center of the block would be 0.6 seconds later. We scored 7,939 predictions and gave every recording equal weight.

| What the forecast used | Average miss |
| --- | ---: |
| The block’s recent movement | **2.533 pixels** |
| Also the tool’s latest movement and position | 2.599 pixels |
| Also the last half-second of interaction | 2.601 pixels |

We had required the extra history to save at least 0.10 pixel over the latest tool reading. It added 0.002 pixel on average. The formal result is **inconclusive** because two test clips shared short stretches of the same rounded positions. Their precise measurements differed. We kept both clips and the original rule.

**The camera matters.** On [30 recordings from another robot](https://huggingface.co/datasets/LeWAM/lewam_eval_pusht_diffusion_wide), the green-block detector fired just four times in 12,900 sampled frames. It never saw enough consecutive frames to issue a forecast. The color rules depend on the original setup.

[Compare the flagged clips side by side, inspect missed predictions and reproduce the checks](validation.md).

## Can we follow the same point when part of an object disappears?

![Rigid motion tracking and the two calibration estimates](screenshots/rigid-motion.jpg)

Imagine covering one end of a T-shaped block with your hand. The center of what you can see moves, even if the block stays still. Reflection now fits the whole T to its visible edges. It can follow both ends of the bar and the tip of the stem as the block slides and turns.

We tested this on [16 new recordings of a robot pushing the block](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task). We took the same image twice and hid about 36% of the visible block in one copy. Across 375 comparisons, the point fixed to the block shifted **2.56 mm** on average. The center of the visible pixels shifted **23.36 mm**. This measures sensitivity to hiding pixels. The millimetres depend on camera calibration.

**Where can it go wrong?** With a cover in place for a full second, one accepted estimate shifted by 26.69 mm and turned by 25.78° relative to the original image. The tracker rejected the next frame. We can estimate which edge is closest to the robot, but two ways of mapping the tool to the table often disagree about whether it touches.

[Replay the real footage, hide part of the block and inspect the largest miss](rigid.md).

## Does watching the robot help predict where the block will go?

Reflection watched [96 real videos of a robot pushing a green block](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task). It tracked the red tool and green block from the camera pixels alone. We learned from 64 recordings and tested on 32 others.

**In this earlier test, watching the tool helped most when looking a second ahead.** The [dataset description](https://huggingface.co/datasets/movensys/dobot_cr3a_pushT_task#success-labels-and-known-caveats) reports that 30 of those 32 test recordings started near the goal. The table pools all forecasts, so longer recordings count more. The later 600 ms comparison above gave each clip equal weight. Smaller errors are better.

| What Reflection watched | 0.3 seconds ahead | 0.6 seconds ahead | 1 second ahead |
| --- | ---: | ---: | ---: |
| Block movement alone | 1.51 px | 2.95 px | 4.69 px |
| Also the tool's latest movement and position relative to the block | 1.51 px | 2.84 px | 4.32 px |
| Also the last half-second of interaction | 1.52 px | 2.84 px | 4.29 px |

There’s a catch. The tool sometimes hides part of the block. That alone can shift the visible center. When the green area stayed roughly constant, the block-only model did better at 0.6 seconds. We still need an independent way to measure the block's physical position.

[Replay real pushes with tracking overlays, examine misses and run the SQL](video-interactions.md).

## What if the same propeller spun faster?

![Still-air thrust predictions compared with recorded changes](screenshots/intervention.jpg)

Researchers at the University of Illinois [tested propellers at different speeds](https://m-selig.ae.illinois.edu/props/volume-1/propDB-volume-1.html). Reflection learned from three designs. We kept two other designs out of training, predicted the change in thrust, then checked what the researchers recorded in still air.

| Propeller | Speed change | Predicted increase | Recorded increase |
| --- | --- | ---: | ---: |
| 11 × 7 inches | 2,869 → 4,879 RPM | 3.34 N | 3.52 N |
| 11 × 8.5 inches | 3,115 → 5,027 RPM | 3.57 N | 3.41 N |

We converted the published measurements and predictions to newtons using the same reference air density. **The model underestimated one change and overestimated the other.** Its average miss was 0.17 N. A simpler fit also missed by 0.17 N. Two comparisons give us little reason to prefer the extra complexity.

**Could we estimate thrust if the force reading were missing?** We hid thrust on 234 measurements with the wind tunnel running. Using the power reading reduced the average miss from 1.44 N to 0.39 N. The simulation above had to predict the speed change without that extra reading.

[Try the local intervention viewer, reveal the measurements and reproduce the tests](interventions.md).

## Did the runner accelerate, or did a marker wobble?

We used [two runs by the same person](https://huggingface.co/datasets/ml303/vector-high-speed-running-motion-force). Cameras tracked three markers on the pelvis. Plates under the track measured how hard the ground pushed up. Reflection estimated acceleration from the markers first, then checked it against the plate readings.

**Tiny position errors can look like huge changes in speed.** We deliberately moved each measured marker up or down by at most half a millimetre. On the faster run, this changed the rear marker's acceleration estimate by 44.39 m/s² using three frames, but only 0.24 m/s² using a curve through 21 frames. Those figures measure sensitivity to added noise.

**Timing mattered.** We calibrated a simple force model on the slower run. On the faster run, we checked 72 overlapping windows across four footfalls.

| How we estimated vertical acceleration | Average difference from the optical estimate |
| --- | ---: |
| Use the measured force at the right time | **2.55 m/s²** |
| Always use the slower run's average | 5.39 m/s² |
| Use force from 100 milliseconds earlier | 21.19 m/s² |

The force model overestimated the upward change in velocity in all four intervals. Pelvic motion is only an approximation of whole-body motion. When markers disagree or plate coverage is uncertain, Reflection keeps those limits visible.

[Explore both sensor traces, query the evidence and reproduce the results](forces.md).

## Can Reflection learn how things move?

Imagine measuring a fish's position twice. A tiny error in either measurement can make it look faster or slower than it is. How many recent positions should we use to estimate its motion?

Reflection tried 66 combinations of motion history and slowing rate on four recordings. It chose to look back **up to four steps** (about 67 milliseconds) and reduce speed by about 4% each step. It also picked a rule that slows pairs approaching within 10 mm of each other.

We froze those choices and checked **9,195 predictions** on four other recordings. Each prediction looked 0.2 seconds ahead. Smaller errors are better.

| What changed | Average distance from the recorded point |
| --- | ---: |
| Previous model, using the last step | 7.27 mm |
| Use the longer history with the previous slowing rate | **6.28 mm** |
| Also use the fitted slowing rate | 6.35 mm |
| Also use the fitted neighbor rule | 6.37 mm |

**Most of the gain came from looking back a little further.** The full fitted rule beat the previous model in all four recordings. The simpler change to motion history did even better on average. We haven't established what forces made the fish move.

The experiment starts with marked points from two cameras. Earlier experiments used these same recordings. [Explore the interactive comparison, see where the rules failed and reproduce the results](learning.md).

## Do walls and nearby objects help predict motion?

We replayed four recordings of zebrafish and asked where each tracked point would be 0.2 seconds later. We could check 9,195 predictions against the later camera observations. Lower error is better.

| Motion rule | Average position error |
| --- | ---: |
| Keep moving at the same velocity | 8.45 mm |
| Also stop outward motion at the tank walls | 8.21 mm |
| Also slow down gradually | **7.27 mm** |
| Also slow the approach of nearby pairs | 7.36 mm |

**Walls and gradual slowing helped. The interaction rule made predictions worse.** Of the 604 scored cases where it changed the endpoint, it helped 202 and hurt 402.

We can also change one track and rerun the whole group. In one simulation, setting track 4's initial velocity to zero shifted track 8's predicted position by 19.59 mm. The recording contains no such intervention, so we don't know whether the real fish would have responded that way.

[Explore the interactive paths, inspect the misses and reproduce the results](dynamics.md).

## What changes if one object stops?

Reflection now saves a version of the observed world at every frame. In one recording, 3.6 seconds in, two tracked points were **100.33 mm apart**. We asked the Blood kernel to project the next 0.2 seconds twice from that same moment.

| What we assumed | Projected distance between tracks 7 and 9 |
| --- | ---: |
| Both keep moving at their last measured velocities | 69.76 mm |
| Track 9 stops immediately and track 7 keeps moving | 84.06 mm |

Stopping track 9 adds **14.30 mm** to the projected distance. The two cameras gave us no usable 3D position for track 9 during that interval. Reflection leaves its recorded position blank and stores both projections separately.

Across the same 9,195 cases, continuing at the last velocity gave an average error of 8.45 mm. Holding the last position gave 15.38 mm. This earlier experiment lets points move independently, even through walls.

[Build the interactive world viewer, inspect the results and try the SQL](world-history.md). This query shows what Reflection knew at 3.6 seconds in recording 8.

```sql
SELECT track, status, last_frame, x / 1000 AS x_mm, y / 1000 AS y_mm, z / 1000 AS z_mm
FROM at_time(8, 3600000000)
ORDER BY track
```

## Is it the same object when it comes back into view?

We used two calibrated cameras looking into a tank of zebrafish. We started from marked points, hid the fish IDs and removed points flagged as obscured. Reflection matched the views, reconstructed 3D positions and tried to keep the same tracking number when each fish reappeared.

| How Reflection searched for a returning fish | Correct returns across 188 gaps |
| --- | ---: |
| Look near its last position | 110 (59%) |
| Predict where it was heading | 132 (70%) |

**The same number can hide a mistake.** Track 9 belonged to the same fish before and after one gap. During the gap, Reflection combined points from two different fish under that number. We counted it as a failure.

Most of the improvement came from gaps lasting a quarter of a second to one second. The tracker retires an unused number after one second. [Explore the 3D replay, camera stills and scoring rules](stereo.md).

## Where did the pink fabric go?

We followed a patch of pink fabric in two camera views of an 85-second robot recording. We drew the bin opening in each view and compared the fabric's position with the robot's gripper readings.

At **3 seconds**, both views showed the patch moving out of the bin outline. Around **60 seconds**, other items hid the fabric. Comparing just the moments before and after the gripper moved left the return unresolved.

Looking through the whole sequence revealed more. Both cameras placed the patch outside the outlines for six frames, then inside for 43 frames after a gap. We can query those sightings and replay the gap. We still can't tell from color alone whether the robot held the same piece of fabric throughout.

The two views gave a joint before-and-after answer for only **3 of 13** gripper intervals. [Explore the synchronized viewer, SQL and limitations](spatial.md#reproduce-and-inspect).

## Can a camera warn us before a robot gripper moves?

We gave a model two wrist-camera images taken 0.2 seconds apart. Once a second, it decided whether to warn. We checked each warning against the robot's sensor log. A change counted if the reading moved at least 10 points on a 0–100 scale within the next second.

| Across 23 recordings | Changes caught | Changes missed | False alarms |
| --- | ---: | ---: | ---: |
| All 562 decisions | 82 | 54 | 166 |
| The 474 times the gripper started still | 36 | 39 | 155 |

**When the gripper started still, fewer than one in five warnings came true.** The model was better at spotting movement already underway. We’re keeping its predictions separate from the events Reflection records.

We also caught a problem with the data. One recording had a different ID but matched a training example for all 283 frames of robot position data. We excluded it before scoring. [Inspect the false alarms, compare simpler rules and reproduce the test](change-warnings.md).

## Can a wrist camera predict the next sensor reading?

We used 80 real robot demonstrations to teach a small model to read a signal associated with the gripper from video. We set aside 20 more demonstrations for testing. At each step the model saw two frames and we hid the rest. Then we checked its prediction against the robot's log.

**What if we just assume nothing changes?** We compared that guess with a forecast from the same two frames. The numbers below are average errors on a 0–100 scale, with each demonstration weighted equally. Lower is better.

| How far ahead? | Keep the current estimate | Predict a new value | Demonstrations where prediction won |
| --- | ---: | ---: | ---: |
| 0.2 seconds | 10.79 | **10.58** | 12 of 20 |
| 1 second | **18.88** | 21.61 | 5 of 20 |

The forecast barely helped at 0.2 seconds. At one second it usually made things worse. In one example the camera estimated 7, predicted 86 and the log showed 0. This result led to the warning experiment above.

The log calls this signal `motor_6`. It cannot tell us whether the robot picked something up. [See the math, replay the misses and reproduce the experiment](world-models.md) or [inspect the scores](../research/droid/results.csv).

## When did the picture and sound change together?

Open a recording in [Reflection Studio](studio.md) on macOS. Drop a local MP4, MOV or M4V onto the window, or choose **Daybreak**. Select a result to jump to that moment in the video. You can edit the SQL and run it with **⌘ Enter**.

The 12-second sample contains two scene changes and two short sounds. Studio measures the picture and sound independently.

| Time | What you see | What you hear |
| --- | --- | --- |
| 4 s | Day turns to sunset | A burst of sound |
| 8 s | Sunset turns to night | Quiet |
| 9 s | The night scene continues | Another burst |

Choose **Coincidences** to find the one pair within 0.2 seconds of each other. The result takes you to **frame 81 at second 4**. The second sound happens a full second after the picture changes, so it stays out of the result.

```sql
SELECT t_s, kind, value, unit
FROM events
ORDER BY t_s, kind
```

Studio measures changes in pixel brightness and audio levels. A spike could come from a camera cut, a passing object or a lighting change. Check the footage to see which explanation fits. Processing stays on your Mac. Opening another video replaces the temporary index.

**How do we check the measurements?** The sample alone would still look right if Studio reported zero brightness for every frame. We also generate a lossless movie and count exactly how many pixels turn white or black. For audio, we vary the duration of a sound while keeping its peak fixed. [See which deliberate mistakes the tests caught](studio.md#testing-the-tests). These checks use generated inputs. Accuracy on everyday recordings remains unmeasured.

[Launch Studio from source](../README.md#run-studio) or [use the existing Python environment](studio.md).

## What happens if we open a second packing station?

**The last order finishes 10 seconds earlier. Across all six orders, total waiting time falls by 37 seconds.**

At second 4, station 1 is packing A. Orders B and C are waiting. D, E and F haven't arrived yet. Reflection makes two copies of that moment. One keeps a single station. The other opens a second station immediately. The same orders arrive at the same times and take the same amount of work in both runs.

| Result | One station | Second station opens at 4 s |
| --- | ---: | ---: |
| Orders packed | 6 | 6 |
| Last order finishes | At 26 s | At 16 s |
| Total time orders spend waiting | 59 s | 22 s |

### Where did the 37 seconds go?

Take order B. It arrives at second 1. With one station, B waits until A finishes at second 8. With two, B starts at second 4 while A keeps going. B's wait drops from 7 seconds to 3. That frees up station 1 for C at second 8, and the rest of the line moves sooner too.

| Time waiting in seconds | A | B | C | D | E | F | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| One station | 0 | 7 | 12 | 13 | 13 | 14 | 59 |
| Two from second 4 | 0 | 3 | 6 | 5 | 4 | 4 | 22 |
| Saved per order | 0 | 4 | 6 | 8 | 9 | 10 | **37** |

Several orders can wait at once. That's why adding up the time each order saves gives a bigger number than the 10 seconds saved on the clock.

This is a [six-order example](../examples/packing/orders.csv) with made-up timings. It assumes the second station is staffed, equipped and ready immediately. A real warehouse would need its own measurements.

## Try the first fork

From the repository root with Python 3.10 or newer, run these commands. The default demo uses only the standard library.

```sh
python3 tools/demo.py
python3 tools/replay.py
python3 -m unittest discover -s tests -v
```

The demo reports `baseline` for one station and `extra` for the second station opening at second 4. The replay prints each arrival, start and finish. [The SQL query](../queries/compare.sql) subtracts arrival time from start time for each order, then adds up the waits.

Try opening the station later with `python3 tools/replay.py examples/packing/orders.csv 8`. Look for which station takes B and C at second 8. To run the summary with DuckDB instead of the default SQLite, use `python3 tools/demo.py --duckdb`.

## Run the Blood kernel

The [packing experiment](../kernel/packing.blood) runs without Python. In Milestone 1, the Blood executable matched all 36 events from the independent Python model. Running it 100 times produced identical output each time. SQLite and DuckDB both returned the results above.

With Blood 0.0.23 on your path, build from the repository root and run the comparison yourself.

```sh
(cd kernel && mkdir -p build && blood test && blood build --release -o build/packing)
export REFLECTION_ENGINE="$PWD/kernel/build/packing"
"$REFLECTION_ENGINE" examples/packing/orders.csv 4
python3 tools/demo.py --engine "$REFLECTION_ENGINE"
python3 -m unittest discover -s tests -v
```

See the [kernel evaluation](kernel-evaluation.md) for the verified Apple Silicon setup, DuckDB check, results and limits. The default Python tests skip the external checks when `REFLECTION_ENGINE` is unset.

## Project notes

- [Contributor instructions](../AGENTS.md) and [milestone handoff](../START_HERE.md)
- [Product and research direction](vision.md)
- [Event contract and ordering rules](contract.md)
- [Synthetic input](../examples/packing/orders.csv) and [expected summary](../examples/packing/expected.csv)

The packing rules use supplied service times. The motion experiments use versioned observations and a small family of candidate rules. Turning arbitrary footage into a working simulation remains a research goal. No private dataset, service account or model key is needed.
