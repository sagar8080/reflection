# Reflection

**Query a video. Fork a moment. Compare the simulation with what happened.**

Reflection is an open-source simulation engine. Studio runs locally on Apple Silicon.

[Run Studio](#run-studio) · [Build the robot demo](docs/studio.md#robot-demo) · [Explore the experiments](docs/walkthroughs.md)

## Find the moment

![Daybreak in Reflection Studio with video, SQL results and synchronized picture and sound tracks](docs/screenshots/studio-events.jpg)

Choose **Coincidences**. Two scene changes and two sounds give one match within 200 ms. Click the row to see **00:04**.

<details>
<summary>See the query and its one matching frame</summary>

![One SQL result at frame 81, four seconds into Daybreak](docs/screenshots/studio-coincidences.jpg)

</details>

## Change the motion

![Studio showing the robot arm, its sensor reading and a fork of the tool path](docs/screenshots/studio-fork.jpg)

Open **Robot arm**. At **00:02**, keeping the tool’s speed puts it **9.58 mm** from the recorded position 600 ms later. Choose **Stop** and the gap grows to **57.94 mm**. Try **Compare speeds** to see all four alternatives.

<details>
<summary>Where did the camera lose the tool?</summary>

![The first tracking error links a 206 mm miss to the original recording at 4.4 seconds](docs/screenshots/studio-tracking.jpg)

Select the first **Tracking errors** row. The camera follows the shaft, then the block. Its estimate of how far and in which direction the tip moved misses by **206 mm**. [How we checked the measurements](docs/perception.md).

</details>

## Run Studio

Drop in a local MP4, MOV or M4V to query picture and sound changes. Motion forks require the robot demo’s sensor data. They project the tool in a straight line and leave contact and block motion unresolved.

<details>
<summary>Launch from source on macOS</summary>

From the repository root with Rust, Xcode Command Line Tools and Python 3.13 installed, run

```sh
python3.13 -m venv .venv
.venv/bin/python3 -m pip install -r studio/requirements.txt
cargo run --locked --manifest-path studio/Cargo.toml --features custom-protocol
```

Daybreak is generated locally. [Prepare the optional robot recording or package the offline app](docs/studio.md#robot-demo).

</details>

[Python simulation](docs/walkthroughs.md#try-the-first-fork) · [Validation](docs/validation.md) · [Vision](docs/vision.md) · [Contributing](AGENTS.md) · [License](LICENSE)
