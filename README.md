# Reflection

**Query a video with SQL. Click a result to see the moment it happened.**

Reflection is an open-source simulation engine in development. Its desktop MVP, **Studio**, turns picture changes and sounds into searchable events on your Mac.

![Reflection Studio showing the sunset frame at 4 seconds, a SQL query and four events on the sample timeline](docs/screenshots/studio-events.jpg)

**When did the picture and sound change together?** The sample has two cuts and two sounds. Only **00:04** matches within 200 milliseconds. The second sound comes a full second after the cut.

<details>
<summary>See how the Coincidences query narrows four events to one match</summary>

![Studio’s Coincidences query returns one row at 4 seconds, frame 81](docs/screenshots/studio-coincidences.jpg)

</details>

## Run Studio on Apple Silicon

<details>
<summary>Build from source with Rust, Xcode Command Line Tools and Python 3.13</summary>

Run from the repository root on macOS.

```sh
python3.13 -m venv .venv
.venv/bin/python3 -m pip install -r studio/requirements.txt
cargo run --locked --manifest-path studio/Cargo.toml --features custom-protocol
```

[Existing Python environment and app bundle](docs/studio.md)

</details>

Choose **Try a sample → Coincidences** and click the row to jump to frame 81. Or drop in a local MP4, MOV or M4V and [write your own query](docs/studio.md#use-the-evidence).

## From observations to simulations

These research viewers run separately from Studio. [Check video measurements against robot readings](docs/perception.md).

### Did the robot touch the block?

![Overhead video with the tracked block, its outline on a grid and two estimates of the distance to the robot tool](docs/screenshots/rigid-motion.jpg)

**Contact is uncertain.** One camera calibration shows a **5.1 mm gap**. Another puts the tool **6.6 mm inside** the block’s outline. [Inspect the same frame](docs/rigid.md#see-it-happen).

### How much more thrust would a faster propeller produce?

![The intervention viewer compares the predicted increase of 3.34 N with the measured increase of 3.52 N](docs/screenshots/intervention.jpg)

**The prediction fell short by 0.18 N.** We kept this propeller out of training, simulated the speed increase, then revealed the lab measurements. [Compare both withheld designs](docs/interventions.md).

---

[Try a simulation with just Python](docs/walkthroughs.md#try-the-first-fork) · [All experiments](docs/walkthroughs.md) · [Validation results](docs/validation.md) · [Vision](docs/vision.md) · [Contributing](AGENTS.md) · [License](LICENSE)
