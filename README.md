# SpaceMouse Pro for CAESAR II

A Windows Python script (`caesar_spacemouse.py`) that reads input from a 3Dconnexion SpaceMouse Pro and translates it into mouse actions and toolbar clicks inside CAESAR II.

> **Note:** This is a workaround, not native 3Dconnexion support. It cannot roll the model or combine movements the way native CAD integrations do (native support would need to come from Hexagon).

## How It Works

CAESAR II does not read the SpaceMouse directly. While CAESAR II is the active window, `caesar_spacemouse.py` reads the puck and emulates mouse input:

- **Left-drag** to orbit
- **Middle-drag** to pan
- **Scroll wheel** to zoom

The script moves your mouse pointer while you move the puck. Only one movement runs at a time—release the puck to switch movements, or push clearly harder in the new direction.

## First-Time Installation (Windows)

1. Install **Miniconda**. On a work computer, check with IT about installation, scripts, and Anaconda licensing.
2. Create `C:\SpaceMouse` and copy `caesar_spacemouse.py` (and `Start_SpaceMouse.bat`, if used) into it.
3. Open **Anaconda Prompt** and create the environment (one-time setup):

   ```bat
   conda create -n spacemouse --override-channels -c conda-forge python=3.12
   conda run -n spacemouse python -m pip install hidapi
   ```

## SpaceMouse Pro Configuration (3DxWare)

1. Install the 3DxWare driver from 3DxWare's official download page (on a work computer, ask IT).
2. Plug the SpaceMouse Pro into a USB port.
3. Open CAESAR II, load a model, and click inside its window.
4. Open the 3Dconnexion **Buttons** panel from the taskbar tray icon.
5. Confirm the heading shows the CAESAR II profile (`prepip` on the piping input screen), not another application.
6. Configure each button as listed below, tick **Disable On-Screen Display**, and click **Close**:

| Button | 3DxWare Setting | Script Action |
| :--- | :--- | :--- |
| `1` | Disabled | Select the 3D view under the pointer |
| `2` | Disabled | Orbit mode / Auto mode |
| `3` | Disabled | Pan mode |
| `4` | Disabled | Not used |
| `FIT` | Disabled | Zoom Extents |
| `Rotation lock` | Disabled | Toggle rotation lock in Auto mode |
| `T`, `R`, `F` | Disabled | Top, Right, and Front views |
| `Roll-view` (curved arrow) | Disabled | Isometric view |
| `MENU` | Leave as is | Not used (opens 3Dconnexion properties) |
| `Esc`, `Ctrl`, `Alt`, `Shift` | Leave as is | Not used (avoid holding while moving the puck) |

Other CAESAR II screens may use separate profiles—apply the same settings there if a pop-up or unexpected action appears. If the view moves twice or jumps, also turn off puck movement actions for CAESAR II in 3DxWare.

## Usage

### Start and Stop

Double-click `Start_SpaceMouse.bat` (kept in the same folder as the script), or run from Anaconda Prompt:

```bat
conda activate spacemouse
cd C:\SpaceMouse
python caesar_spacemouse.py
```

- Keep the console window open (you can minimize it).
- If CAESAR II runs as administrator, run Anaconda Prompt as administrator too.
- Click into CAESAR II, select the **Orbit** tool, point at the 3D view, and press puck button **1**. Do this after every start and whenever you reopen the 3D view.
- To stop the script, click its window and press `Ctrl+C`.

### Teaching Toolbar Locations (Once)

On first run, the on-screen banner prompts you for each toolbar button. Hover over the matching CAESAR II toolbar button to verify its name, hold the puck key until the banner reads `RELEASE NOW` (2 seconds), then release:

| Hold Puck Key | Point At Toolbar Button |
| :--- | :--- |
| `2` | Orbit |
| `3` | Pan |
| `FIT` | Zoom Extents |
| `T` | Top view |
| `R` | Right view |
| `F` | Front view |
| `Roll-view` | Isometric view |

Positions are stored inside the CAESAR II window in `toolbar_spots.json` in the script folder. Re-teach them if your toolbar or window layout changes:

- **Fix one button:** Hold its puck key over the right toolbar button again to overwrite the saved position.
- **Reset all buttons:** Stop the script (`Ctrl+C`), delete `C:\SpaceMouse\toolbar_spots.json`, and restart.

### Controls and Modes

A banner at the top of the screen displays the active mode.

| Puck Key | Function |
| :--- | :--- |
| `1` | Select the 3D view under the pointer |
| `2` | Orbit mode; press again for Auto mode |
| `3` | Pan mode |
| `Rotation lock` | Auto mode only: toggle rotation off / on (off at every start) |
| `FIT` | Zoom Extents |
| `T` / `R` / `F` | Top / Right / Front view |
| `Roll-view` (curved arrow) | Isometric view |

| Puck Movement | Result |
| :--- | :--- |
| Tilt forward / back | Orbit (tilt the model) |
| Rotate clockwise / counterclockwise | Orbit (turn the model) |
| Slide left / right, lift / press | Pan |
| Slide toward you / away | Zoom in / out |
| Tilt left / right | Nothing (no roll) |

| Mode | Allowed Movements | Notes |
| :--- | :--- | :--- |
| **Auto** (default at startup) | Orbit, pan, zoom | Follows the strongest movement; requires the Orbit tool selected |
| **Auto, rotation locked** | Pan, zoom | Banner displays `ROTATION LOCKED`; lock resets to off on start |
| **Orbit** | Orbit, zoom | Ignores sliding left, right, up, and down |
| **Pan** | Pan, zoom | Ignores tilt and rotation |

## Troubleshooting

| Problem | What to Try |
| :--- | :--- |
| No SpaceMouse found | Check the USB cable and restart the script. |
| Nothing moves | Click into CAESAR II, point at the 3D view, and press `1`. Match administrator elevation if CAESAR II runs as admin. |
| Script seems frozen | Click the Anaconda Prompt window and press `Esc` (text selection pauses console output). |
| Key does nothing or triggers wrong action | Check the `Button bit` number printed in the prompt against the `*_BIT` constants at the top of `caesar_spacemouse.py`. |
| A movement is backwards | Flip the matching `SIGN` value between `1` and `-1` at the top of `caesar_spacemouse.py` (see inline comments) and restart. |
| Tooltips appear while moving | Expected behavior as the pointer passes over model elements. |
| Elements get selected | Selection requires a double-click; confirm you are running the latest version of the script. |
