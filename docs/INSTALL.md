# Putting FLX-Pad on an iPad

FLX-Pad is not in the App Store. You build it on your own Mac with Xcode and your own free Apple ID,
which Apple allows for personal use with these limits:

- the app runs for **7 days**; then run the install command again;
- at most 3 such apps on a device.

## Once

1. Install **Xcode** from the App Store and open it once. Under Xcode → Settings → Accounts, add your
   Apple ID, then choose **Manage Certificates → + → Apple Development**.
2. Install [Homebrew](https://brew.sh), then:

   ```sh
   brew install xcodegen uv
   ```

3. Install [Mixxx](https://mixxx.org) 2.6 or later, open it once and quit it.
4. Clone this repository:

   ```sh
   git clone https://github.com/akaashdash/flx-pad.git && cd flx-pad
   ```

5. Plug the iPad into the Mac, unlock it and tap **Trust**.
6. On the iPad, switch on **Developer Mode**: Settings → Privacy & Security → Developer Mode. The
   iPad restarts. (The switch only appears once the iPad has been connected to a Mac with Xcode.)

## Install

From the repository's folder, with the iPad on the cable and unlocked:

```sh
tools/setup.sh
```

It checks that everything above is there and says what is missing, builds the app and puts it on the
iPad, copies the mappings into Mixxx, and tells you the two things only you can do:

- **The first time,** the Mac asks for its login password several times while signing: answer
  **Always Allow**. The app will then not open until your Apple ID is trusted on the iPad:
  Settings → General → VPN & Device Management → your Apple ID → Trust. Run `tools/setup.sh` again.
- **Each time the iPad is plugged in,** if Mixxx does not list it: open **Audio MIDI Setup** on the
  Mac, choose Window → Show Audio Devices and click **Enable** under the iPad.

Then open Mixxx on the iPad with a mapping of your choice:

```sh
uv run --no-project tools/link_ipad.py rekordbox     # or built-in, or extended
```

## Every 7 days

Plug the iPad in and run `tools/install_on_ipad.sh` (or `tools/setup.sh`) again.

## The parts, if you want them one at a time

| Command | What it does |
| --- | --- |
| `tools/install_on_ipad.sh` | builds the app and installs it on the connected iPad |
| `sh tools/install_mappings.sh` | copies the three mappings into Mixxx (quit Mixxx first) |
| `uv run --no-project tools/link_ipad.py <mapping>` | selects a mapping for the iPad in Mixxx and opens Mixxx with two tracks |
