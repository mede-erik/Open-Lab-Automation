# Wiring diagram images: the set-ups of the measurements

The pictures that the connection window shows before a measurement: which instrument goes where. There are **39**, and
all of them are drawn by a script:

```bash
python scripts/draw_setups.py                  # draw them all
python scripts/draw_setups.py --only ripple    # those with this text in their name
```

How the window works is explained in [`wiring.md`](wiring.md).

## How to change one

* **A detail of the drawing**: change its function in `scripts/draw_setups.py` (the name of the function is the name of
  the picture) and run the script. `tests/test_draw_setups.py` checks that the files are up to date.
* **A drawing of your own**: save it **with the same name** over the file (`filter.svg`). The script sees that the
  file is not as it wrote it, also if you only changed a detail, and does not touch it any more. To use a `.png`, `.jpg` or
  `.webp`, delete the `.svg` too, because the `.svg` comes first: the script does not write it again while the other is there.
* **To see it** without starting any measurement, `python -m frontend.ui.WiringDialog filter` (the name of the module).
  With other parameters, for example the amplifier **with** an attenuator, give a measurement file and the language too:
  `python -m frontend.ui.WiringDialog amplifier my_measurement.amp it`.

| What | Rule |
|---|---|
| Format | **SVG** (stays sharp at any size); a PNG at least **1500 px wide** |
| Proportions | **Landscape**, about 2:1 or 16:9, on white: the window shows it on white with the dark theme too |
| Words | None: the numbered list under the picture has them, in the right language. Only short labels that are the same in every language (`P1`, `CH1`, `CAL`, `GND`). With words, one file for each language: `filter_it.svg`, `filter_en.svg`... They come before `filter.svg` |
| Colours | **Black** = signal, coaxial cable; **red** = positive; **blue** = negative, ground (the second wire of a shunt is black: it is not on the ground); **green** and a double frame = the device under test; **orange** = the calibration plane, a warning |
| Dashed | What is not always there |
| Test leads | Short and black, inside the calibration. A cable **measured before** is grey and wavy, a cable **under test** is green |

## When a new measurement needs one

1. List it in the `images` of the module's `wiring.json`, and write its card here, with the next number.
2. Write its function in `scripts/draw_setups.py` and run the script.

Until it is drawn, `python scripts/make_picture_placeholders.py` can write a **placeholder**: a grey `.svg` file with the
text of the card. It has the mark `OLA-PLACEHOLDER`, so the program ignores it and shows its own diagram. The script reads
this page and never overwrites a drawing; with `--check` it only says which pictures are drawn (`drawn`), which are
placeholders and which are missing.

---

## The 39 images

## 1. Cable, transmission

![Cable, transmission](../ola/modules/cable/cable_transmission.svg)

* **File**: `cable_transmission`
* **Folder**: `ola/modules/cable/`
* **When it is seen**: cable measurement in transmission (the normal case, the loss between the two ports).
* **What it shows**: the VNA with **P1 and P2**, two equal test leads and the **cable under test** between them, green
  and coiled.
* **Details**: the ends of the cable are **A** (on P1) and **B** (on P2); the calibration planes are at the ends of
  the test leads.

## 2. Cable, reflection with open end

![Cable, reflection with open end](../ola/modules/cable/cable_reflection_open.svg)

* **File**: `cable_reflection_open`
* **Folder**: `ola/modules/cable/`
* **When it is seen**: measurement in reflection, with the far end **open** (the default case of reflection).
* **What it shows**: only **P1** is connected; the cable under test ends in the air: **OPEN**.
* **Details**: **P2** has its cap: nothing goes on it.

## 3. Cable, reflection with short-circuited end

![Cable, reflection with short-circuited end](../ola/modules/cable/cable_reflection_short.svg)

* **File**: `cable_reflection_short`
* **Folder**: `ola/modules/cable/`
* **When it is seen**: measurement in reflection with the far end **short-circuited**.
* **What it shows**: the same as image 2, with a **short** on the far end: **SHORT**.
* **Details**: only the far end changes from image 2.

## 4. Return loss

![Return loss](../ola/modules/return_loss/return_loss.svg)

* **File**: `return_loss`
* **Folder**: `ola/modules/return_loss/`
* **When it is seen**: return loss / VSWR measurement of a device (an input, an adapter, a connector).
* **What it shows**: **P1** goes, with a test lead, to the connector of the device under test.
* **Details**: **P2** is not used; the calibration plane is at the end of the test lead.

## 5. Antenna

![Antenna](../ola/modules/antenna/antenna.svg)

* **File**: `antenna`
* **Folder**: `ola/modules/antenna/`
* **When it is seen**: measurement of the impedance and return loss of an antenna.
* **What it shows**: **P1** goes, with a test lead, to the connector of an antenna on its mast.
* **Details**: the antenna is in its position of use, with **no people and no metal** around (the two signs).

## 6. Filter

![Filter](../ola/modules/filter/filter.svg)

* **File**: `filter`
* **Folder**: `ola/modules/filter/`
* **When it is seen**: measurement of the response of a filter (low-pass, high-pass, band-pass, band-stop).
* **What it shows**: the filter between **P1** and **P2**, with two test leads.
* **Details**: **IN** goes to P1 and **OUT** to P2; the symbol (three waves) is good for every type of filter.

## 7. Attenuator

![Attenuator](../ola/modules/attenuator/attenuator.svg)

* **File**: `attenuator`
* **Folder**: `ola/modules/attenuator/`
* **When it is seen**: measurement of an attenuator (fixed, or a step of a stepped one).
* **What it shows**: the same as image 6, with the symbol of an attenuator (resistors in a pi, dB).
* **Details**: **IN** goes to P1 and **OUT** to P2.

## 8. Amplifier, direct connection

![Amplifier, direct connection](../ola/modules/amplifier/amplifier.svg)

* **File**: `amplifier`
* **Folder**: `ola/modules/amplifier/`
* **When it is seen**: measurement of the amplifier **without** an input attenuator.
* **What it shows**: the amplifier between **P1** and **P2**, and its **power supply** with + in red and − in blue.
* **Details**: the warning **P2 MAX**: the output of the amplifier must not exceed the maximum power of port 2.

## 9. Amplifier with an input attenuator

![Amplifier with an input attenuator](../ola/modules/amplifier/amplifier_with_attenuator.svg)

* **File**: `amplifier_with_attenuator`
* **Folder**: `ola/modules/amplifier/`
* **When it is seen**: when the measurement file has `input_attenuation_db` (an attenuator in front of the amplifier).
* **What it shows**: the same as image 8, with the attenuator between **P1** and the input of the amplifier.
* **Details**: the attenuator is **inside the calibration**: the calibration plane is after it.

## 10. Ripple and noise, probe only

![Ripple and noise, probe only](../ola/modules/ripple/ripple.svg)

* **File**: `ripple`
* **Folder**: `ola/modules/ripple/`
* **When it is seen**: ripple measurement **without** an electronic load (the power supply already has its load).
* **What it shows**: the board under test, with the **oscilloscope probe on its output capacitor**; the probe goes to
  **CH1**.
* **Details**: the enlargement shows the **tip on +** and the **ground spring on −**, right beside it (a long ground
  lead shows false peaks); the limit of **20 MHz** is on.

## 11. Ripple and noise, with load

![Ripple and noise, with load](../ola/modules/ripple/ripple_with_load.svg)

* **File**: `ripple_with_load`
* **Folder**: `ola/modules/ripple/`
* **When it is seen**: when the measurement file has the **load currents** (`conditions`): the program switches on the
  electronic load.
* **What it shows**: the same as image 10, with the **electronic load** on the output, + to + and − to −, with short
  thick cables.
* **Details**: the probe stays **on the capacitor**, not on the load.

## 12. Efficiency

![Efficiency](../ola/modules/efficiency/efficiency.svg)

* **File**: `efficiency`
* **Folder**: `ola/modules/efficiency/`
* **When it is seen**: efficiency measurement (input, output, load, datalogger). One image for all cases, therefore
  **generic**.
* **What it shows**: the **input supply**, a **shunt** on the positive, the **converter under test**, the **electronic
  load**, and the **datalogger** with three pairs of wires: **IIN** (the ends of the shunt), **VIN** (the input of the
  converter), **VOUT** (its output).
* **Details**: both wires of **IIN** are on the positive, so the second one is black and not blue;
  **VIN** is read after the shunt, at the converter; the numbers of the channels are in the list, that is
  written from the file; the **auxiliary supply** (for the control of the converter) is dashed, because it is not
  always there.

## 13. Line and load regulation

![Line and load regulation](../ola/modules/regulation/regulation.svg)

* **File**: `regulation`
* **Folder**: `ola/modules/regulation/`
* **When it is seen**: line and load regulation measurement of a converter (one image for all cases).
* **What it shows**: the **supply**, the **converter under test**, the **electronic load** with short thick cables,
  and the **voltmeter** (or a channel of the datalogger) with thin wires.
* **Details**: the wires of the voltmeter are **on the output terminals of the converter**, not at the end of the load
  cables; the pair on the input is dashed: it is needed only if the input is read too.

## 14. Return loss, device behind a measured cable

![Return loss, device behind a measured cable](../ola/modules/return_loss/return_loss_with_cable.svg)

* **File**: `return_loss_with_cable`
* **Folder**: `ola/modules/return_loss/`
* **When it is seen**: when the measurement file has the correction for a cable (`correction`): the device is at the
  end of a cable that was measured.
* **What it shows**: the same as image 4, with the **measured cable** (grey, wavy, **A** and **B**) between the test
  lead and the device.
* **Details**: the calibration plane is **before the cable**: the cable is not in the calibration.

## 15. Antenna behind a measured cable

![Antenna behind a measured cable](../ola/modules/antenna/antenna_with_cable.svg)

* **File**: `antenna_with_cable`
* **Folder**: `ola/modules/antenna/`
* **When it is seen**: like 14, but for the antenna measurement.
* **What it shows**: the same as image 5, with the **measured cable** between the test lead and the antenna.
* **Details**: the calibration plane is **before the cable**.

## 16. Filter with accessories (cables or attenuators) on both ports

![Filter with accessories (cables or attenuators) on both ports](../ola/modules/filter/filter_with_fixtures.svg)

* **File**: `filter_with_fixtures`
* **Folder**: `ola/modules/filter/`
* **When it is seen**: when the measurement file has the correction (`correction`) on both ports: the filter is behind
  cables, adapters or attenuators that were measured.
* **What it shows**: the same as image 6, with an **accessory** on each side, grey and wavy.
* **Details**: the calibration planes are **before the accessories**.

## 17. Attenuator with accessories on both ports

![Attenuator with accessories on both ports](../ola/modules/attenuator/attenuator_with_fixtures.svg)

* **File**: `attenuator_with_fixtures`
* **Folder**: `ola/modules/attenuator/`
* **When it is seen**: like 16, for the attenuator measurement.
* **What it shows**: the same as image 16, with the attenuator in the middle.
* **Details**: the calibration planes are **before the accessories**.

## 18. Bode plot

![Bode plot](../ola/modules/bode/bode.svg)

* **File**: `bode`
* **Folder**: `ola/modules/bode/`
* **When it is seen**: Bode plot measurement (gain and phase of a circuit) with a function generator and an
  oscilloscope, when it is not a loop gain (image 27).
* **What it shows**: the **function generator** into the input of the **circuit under test**, and two equal probes:
  **CH1** on the input of the circuit (the reference), **CH2** on its output.
* **Details**: **CH1** is on the circuit, not at the output of the generator; the grounds of the two probes are on the
  ground of the circuit.

## 19. Time domain (TDR): where a fault is along a cable

![Time domain (TDR): where a fault is along a cable](../ola/modules/tdr/tdr.svg)

* **File**: `tdr`
* **Folder**: `ola/modules/tdr/`
* **When it is seen**: time-domain measurement of a line (cable) with the VNA.
* **What it shows**: **P1** goes, with a test lead, to a long line with a **fault**; its far end is **OPEN**,
  **SHORT** or on a device (**Z**).
* **Details**: the distance **d** is measured from the calibration plane.

## 20. S-parameters

![S-parameters](../ola/modules/sparameters/sparameters.svg)

* **File**: `sparameters`
* **Folder**: `ola/modules/sparameters/`
* **When it is seen**: measurement of the raw S-parameters of any device.
* **What it shows**: the device between **P1** and **P2**.
* **Details**: the lead of **P2** is dashed: it is needed only for **S21**, **S12** and **S22**.

## 21. Component in series

![Component in series](../ola/modules/component/component_series.svg)

* **File**: `component_series`
* **Folder**: `ola/modules/component/`
* **When it is seen**: impedance of a component with the `method` `series` (the default).
* **What it shows**: a small board between **P1** and **P2**, with the component (**Z**) **in the line**.
* **Details**: the calibration planes are at the **pads of the component**, not at the connectors: the tracks of the
  board are inside the calibration, or their length would be measured as inductance.

## 22. Component in shunt

![Component in shunt](../ola/modules/component/component_shunt.svg)

* **File**: `component_shunt`
* **Folder**: `ola/modules/component/`
* **When it is seen**: impedance of a component with the `method` `shunt`.
* **What it shows**: the same board: a line from **P1** to **P2**, and the component **from the line to ground**.
* **Details**: the calibration plane is at the point of the line where the component goes; short leads: their
  inductance is measured too.

## 23. Component in reflection

![Component in reflection](../ola/modules/component/component_reflection.svg)

* **File**: `component_reflection`
* **Folder**: `ola/modules/component/`
* **When it is seen**: impedance of a component with the `method` `reflection`.
* **What it shows**: the component from **P1** **to ground**.
* **Details**: the calibration plane is at the pad of the component; **P2** is not used.

## 24. Quartz crystal

![Quartz crystal](../ola/modules/crystal/crystal.svg)

* **File**: `crystal`
* **Folder**: `ola/modules/crystal/`
* **When it is seen**: measurement of the equivalent circuit of a quartz crystal.
* **What it shows**: the same as image 21, with the symbol of a crystal.
* **Details**: the calibration planes are at the pads of the crystal; short leads.

## 25. Efficiency with resistors as the load

![Efficiency with resistors as the load](../ola/modules/resistive_efficiency/resistive_efficiency.svg)

* **File**: `resistive_efficiency`
* **Folder**: `ola/modules/resistive_efficiency/`
* **When it is seen**: efficiency measurement with a kit of resistors.
* **What it shows**: the same as image 12, with the **resistors of the kit** in place of the electronic load: one is
  connected, the others wait.
* **Details**: the arrow: the program asks for the next one, with the supply off.

## 26. Pulse on an electronic load

![Pulse on an electronic load](../ola/modules/pulse_load/pulse_load.svg)

* **File**: `pulse_load`
* **Folder**: `ola/modules/pulse_load/`
* **When it is seen**: current pulse of an electronic load on a circuit.
* **What it shows**: the output of the circuit under test on the **electronic load**, + to + and − to −, with short
  thick cables.
* **Details**: the shape of the current is over the cables and on the display of the load.

## 27. Bode plot of a loop gain

![Bode plot of a loop gain](../ola/modules/bode/bode_loop.svg)

* **File**: `bode_loop`
* **Folder**: `ola/modules/bode/`
* **When it is seen**: Bode plot measurement of a loop (`loop`): a converter, a regulator.
* **What it shows**: the loop is opened between **VOUT** and the feedback (**FB**) and closed by a
  small resistor **R**; the **function generator** goes across it through an **injection transformer**.
* **Details**: **CH1** is on the side of FB (the signal goes in), **CH2** on the side of VOUT (it comes back); the
  generator is never on the loop directly, because its shield is at ground.

## 28. Filter with an accessory on port 1

![Filter with an accessory on port 1](../ola/modules/filter/filter_with_fixture_port1.svg)

* **File**: `filter_with_fixture_port1`
* **Folder**: `ola/modules/filter/`
* **When it is seen**: like 16, with the correction on port 1 only.
* **What it shows**: the same as image 16, with the accessory on **P1** only.
* **Details**: the calibration plane of **P1** is before the accessory, the one of **P2** is at the device.

## 29. Filter with an accessory on port 2

![Filter with an accessory on port 2](../ola/modules/filter/filter_with_fixture_port2.svg)

* **File**: `filter_with_fixture_port2`
* **Folder**: `ola/modules/filter/`
* **When it is seen**: like 16, with the correction on port 2 only.
* **What it shows**: the same as image 16, with the accessory on **P2** only.
* **Details**: the calibration plane of **P2** is before the accessory, the one of **P1** is at the device.

## 30. Attenuator with an accessory on port 1

![Attenuator with an accessory on port 1](../ola/modules/attenuator/attenuator_with_fixture_port1.svg)

* **File**: `attenuator_with_fixture_port1`
* **Folder**: `ola/modules/attenuator/`
* **When it is seen**: like 17, with the correction on port 1 only.
* **What it shows**: the same as image 17, with the accessory on **P1** only.
* **Details**: the calibration plane of **P1** is before the accessory, the one of **P2** is at the device.

## 31. Attenuator with an accessory on port 2

![Attenuator with an accessory on port 2](../ola/modules/attenuator/attenuator_with_fixture_port2.svg)

* **File**: `attenuator_with_fixture_port2`
* **Folder**: `ola/modules/attenuator/`
* **When it is seen**: like 17, with the correction on port 2 only.
* **What it shows**: the same as image 17, with the accessory on **P2** only.
* **Details**: the calibration plane of **P2** is before the accessory, the one of **P1** is at the device.

## 32. Amplifier with accessories on both ports

![Amplifier with accessories on both ports](../ola/modules/amplifier/amplifier_with_fixtures.svg)

* **File**: `amplifier_with_fixtures`
* **Folder**: `ola/modules/amplifier/`
* **When it is seen**: amplifier measurement with the correction (`correction`) on both ports, and no `input_attenuation_db`
  (with both there is no image: the program shows its diagram).
* **What it shows**: the same as image 8, with a measured cable or attenuator on each side.
* **Details**: the calibration planes are **before the accessories**: the correction takes them out.
  Leaving out the one on **P1** can overdrive the amplifier.

## 33. Amplifier with an accessory on port 1

![Amplifier with an accessory on port 1](../ola/modules/amplifier/amplifier_with_fixture_port1.svg)

* **File**: `amplifier_with_fixture_port1`
* **Folder**: `ola/modules/amplifier/`
* **When it is seen**: like 32, with the correction on port 1 only.
* **What it shows**: the same as image 32, with the accessory on **P1** only.
* **Details**: the calibration plane of **P1** is before the accessory, the one of **P2** is at the device.

## 34. Amplifier with an accessory on port 2

![Amplifier with an accessory on port 2](../ola/modules/amplifier/amplifier_with_fixture_port2.svg)

* **File**: `amplifier_with_fixture_port2`
* **Folder**: `ola/modules/amplifier/`
* **When it is seen**: like 32, with the correction on port 2 only.
* **What it shows**: the same as image 32, with the accessory on **P2** only.
* **Details**: the calibration plane of **P2** is before the accessory, the one of **P1** is at the device.

## 35. Cable, transmission, with accessories on both ports

![Cable, transmission, with accessories on both ports](../ola/modules/cable/cable_transmission_with_fixtures.svg)

* **File**: `cable_transmission_with_fixtures`
* **Folder**: `ola/modules/cable/`
* **When it is seen**: cable measurement in transmission with the correction (`correction`) on both ports.
* **What it shows**: the same as image 1, with a measured adapter or short cable (grey) on each side of
  the cable under test (green).
* **Details**: the calibration planes are **before the accessories**: the correction takes them out.

## 36. Cable, transmission, with an accessory on port 1

![Cable, transmission, with an accessory on port 1](../ola/modules/cable/cable_transmission_with_fixture_port1.svg)

* **File**: `cable_transmission_with_fixture_port1`
* **Folder**: `ola/modules/cable/`
* **When it is seen**: like 35, with the correction on port 1 only.
* **What it shows**: the same as image 35, with the accessory on **P1** only.
* **Details**: the calibration plane of **P1** is before the accessory, the one of **P2** is at the cable.

## 37. Cable, transmission, with an accessory on port 2

![Cable, transmission, with an accessory on port 2](../ola/modules/cable/cable_transmission_with_fixture_port2.svg)

* **File**: `cable_transmission_with_fixture_port2`
* **Folder**: `ola/modules/cable/`
* **When it is seen**: like 35, with the correction on port 2 only.
* **What it shows**: the same as image 35, with the accessory on **P2** only.
* **Details**: the calibration plane of **P2** is before the accessory, the one of **P1** is at the cable.

## 38. Cable, reflection with open end, with an accessory

![Cable, reflection with open end, with an accessory](../ola/modules/cable/cable_reflection_open_with_fixture.svg)

* **File**: `cable_reflection_open_with_fixture`
* **Folder**: `ola/modules/cable/`
* **When it is seen**: cable measurement in reflection, open end, with the correction on port 1.
* **What it shows**: the same as image 2, with the measured accessory between the test lead and the cable.
* **Details**: the calibration plane is **before the accessory**.

## 39. Cable, reflection with short-circuited end, with an accessory

![Cable, reflection with short-circuited end, with an accessory](../ola/modules/cable/cable_reflection_short_with_fixture.svg)

* **File**: `cable_reflection_short_with_fixture`
* **Folder**: `ola/modules/cable/`
* **When it is seen**: cable measurement in reflection, short-circuited end, with the correction on port 1.
* **What it shows**: the same as image 3, with the measured accessory between the test lead and the cable.
* **Details**: the calibration plane is **before the accessory**.

The **time log** has no image: its connections depend on the file (the numbered list says what to connect).
