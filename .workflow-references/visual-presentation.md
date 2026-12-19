---
id: visual-presentation
scope: "Direction, token, color, structure and display rules for the subtitle window, its themes and the settings window: direction proposed before building with named defaults avoided, total tokenization and role-based naming, restricted value sets per dimension, default Morandi palette, derived-tone discipline, hierarchy, spacing, alignment, type scale, set classification, nested-figure display, and the subtitle window application (V1)"
read-when: "Building or reviewing the subtitle window, a theme, the settings window or the tray icons (PHASE 2 milestone M5, Step 3 visual presentation)"
depends-on: [subtitle-output]
priority: P1
tags: [visual, themes, color, tokens, layout]
---

# Visual Presentation Rules (Subtitle Window and Settings)

> **Scope:** rules for everything the tool shows on screen. The output is
> screen-only: nothing here covers print. The transcript file, the log and
> console output are text and are not bound by this file.

---

## Applicability (this file is binding only when the condition holds)

**Binding** for the subtitle window, its themes, the settings window, dialogs
and the tray icons -- any layout where a reader perceives grouping and
hierarchy.

**Not binding** for text-only output: the transcript file, logs, the PC test
report, console output.

**Once binding, every family inside binds together.** Direction (what the look
starts from), T (how values are stored), C (which colors), H (how it is
arranged), G (how sets are drawn) and V1 (what the subtitle window must make
legible) all apply. A single dialog is not exempt from the token rules -- T5's
scope note states why.

---

## Precedence (settle color conflicts in this order)

1. **A confirmed user color wins** (rule C2): a color the user sets for the
   original or translation line is used as given, never overwritten by a
   default -- it may only draw the V1 contrast warning.
2. **Morandi fills every gap** (rule C1) -- surfaces, dividers, the settings
   window, and anything else the workflow invents.
3. **The color budget (C3) applies to the result of 1 + 2 combined**, not to
   each source separately.

---

## Direction (settle it before the first value is chosen)

A request with no visual direction, or only adjectives ("modern", "clean"),
does not leave the look open: it hands the look to the model's house style.

- **The four built-in themes are confirmed** by name and character
  (`subtitle-output.md` DI2); their exact values, the subtitle typeface and
  the settings window's look are not. For those, propose 3-4 distinct
  directions before building -- each as ground color / accent color /
  typeface / a one-line reason tied to reading subtitles over video -- and
  let the user pick. If the user asked not to wait ("generate now"), pick
  one, name it and its reason in one line, and build it.
- **Named defaults are choices, not starting points.** Unless the user or a
  stated reason calls for them, do not reach for: a cream or off-white ground,
  italic accent words in headlines, numbered "01 / 02 / 03" section labels,
  monospace labels, or pill-shaped buttons.
- The Precedence still holds: Direction decides which legal choice the look
  starts from; it never licenses a color the Precedence rules out.

---

## Token rules (how every value in this file is stored)

Everything else here decides *values*; these decide how they are **stored**.
They bind wherever this file binds -- no dialog is too small, and there is no
"mostly tokenized" state to aim at.

### T1 -- Every design decision is a named token

No raw color, length, size, weight, radius, shadow, opacity or duration
appears in the **composed layer** -- the Qt stylesheets (`.qss`) and the
widget and paint code that render the windows. Each refers to a name defined
in one place: the token module and the theme files.

**Is this value a decision?** *Could someone legitimately want it changed
across the whole app?* If yes, it needs a name.

**Not decisions, so not tokens:** a circle's 50% radius, an aspect ratio, a
1px hairline that is the smallest renderable line, a value computed from a
token, a structural number inside one self-contained widget.

### T2 -- Fix the legal value set for every dimension, not for color alone

Fix each set **before** building:

| Dimension | Set | Note |
|-----------|-----|------|
| Spacing | 5-7 ratio steps (e.g. 4, 8, 12, 16, 24, 32, 48) | Steps grow, so no two gaps land 3px apart |
| Type size | <= 7 steps (H4) | Each step has a named job; the user's font-size setting scales the whole set |
| Font weight | <= 3 | Regular, medium, bold is complete |
| Corner radius | 1-3 across the app | Every G3/G4 figure shares **one** of them |
| Shadow / outline | <= 2 levels | The text outline of *Outline only* is one of them |
| Opacity | <= 4 steps | The user's background-opacity setting picks from a range, named as one token |
| Motion duration | <= 3 | Only when something moves (the scroll of an older pair) |

**A value outside its set may not be typed.** Spacing is the set most often
improvised, so start there.

### T3 -- Name by role, not by appearance

- **Primitive** -- a position in a set: `grey_700`, `space_4`, `radius_sm`.
  Means nothing on its own.
- **Semantic** -- a *role* pointing at a primitive: `surface_window`,
  `text_original`, `text_translation`, `text_partial`, `mark_source`,
  `state_recording`, `space_pair_gap`.

**The composed layer consumes semantic tokens.** A theme is a mapping of the
semantic roles to primitives, so switching themes re-points roles and changes
no layout code. A token named for appearance becomes a lie the day a theme
changes it. Keep the semantic layer small.

### T4 -- An exception is added to the system by name

A value with no token is never typed inline. Two legal moves: add it to the
set as a **named** exception, or change the design so an existing token fits.

### T5 -- The target is 100%, and 95% is not 95% of the benefit

At partial coverage a global change is still a values edit **plus** a full
manual audit, because the leftovers are unmarked. Total is also the only
checkable target.

**The check (an empty result is the pass):** scan the composed layer for raw
values and report the observed count, never an impression. A portable form,
run from the project root, with the source folder, the token module and the
theme folder adjusted to the project:

```sh
grep -rnE '#[0-9a-fA-F]{3,8}\b|\b(rgba?|hsla?)\(|\b[0-9]+(\.[0-9]+)?(px|pt|em)\b|QColor\([0-9"#]|set(Point|Pixel)Size\([0-9]' \
  --include='*.py' --include='*.qss' src | grep -v -E 'tokens\.py|themes/'
```

Every hit is either a defect or one of T1's structural constants. A hit left
standing is **named in the report with its reason**. A test that fails the
build on a hit is the stronger form, because it stops a regression instead of
producing a number someone has to read.

> **Scope note.** The wider literature exempts the genuine one-off. This file
> refuses that exemption: a dialog whose "one-off" status was guessed at is
> exactly the dialog that ships raw values.

---

## Color rules

### C1 -- No main color of its own -> use the Morandi system

When elements carry no inherent color -- the settings window, surfaces,
dividers -- draw all color from the Morandi palette below. Do not invent a
palette; do not reach for saturated defaults (pure `#FF0000`, framework
primary blues).

### C2 -- Elements carry a main color -> extract it

When the user sets a color for the original or translation line, use it as
found, not "corrected" toward Morandi. **Overflow fallback:** more distinct
main colors than the C3 budget allows -> render the rest in Morandi.

### C3 -- Derive tones; never add hues

**Count base colors, not tones.** Tints, shades and transparency variants of a
base color do not count as additional colors. Pure white and pure black do not
count either -- they are the ground and the ink. Black must be **chosen**, not
arrived at because a tool defaulted to `#000`, and a dark that occupies area
belongs to a base color's ramp.

- **Budget:** 1-2 base colors is the normal case. **3 is the hard maximum.**
- **To get more tones, move lightness, not hue**, or lower the opacity of the
  base over the surface behind it -- the glass themes are this move.
- **The palette bounds cap base colors, not the ramp.** Once a base is
  admitted, its lightness and transparency steps may run past the palette's
  35% and 95% lightness bounds. Keep hue and saturation fixed, and verify
  contrast on the step actually used.
- Two elements that must be told apart are told apart by a *step on the ramp*
  first, and by size, spacing or layout second -- a fourth hue is not an
  available move.

---

## The Morandi palette (36 swatches, sRGB)

Muted, grey-mixed, low-chroma. Use these values verbatim.

| | | | | | |
|---|---|---|---|---|---|
| `#D7CBB1` | `#C4B8A2` | `#C0CAD6` | `#ADB1B4` | `#DEE3DD` | `#B6C5B2` |
| `#B4B0A4` | `#A2998A` | `#8895A8` | `#A0A5B9` | `#96A28C` | `#7B876F` |
| `#DFD3D7` | `#656364` | `#935256` | `#6A4D52` | `#EFEAE4` | `#CCC2B8` |
| `#D3D2CE` | `#E1CDCF` | `#A3787F` | `#ECCFD4` | `#FBEAD6` | `#C7B6A6` |
| `#FCFAED` | `#ECEBE7` | `#A7A6AB` | `#7B7581` | `#929093` | `#BFBDBE` |
| `#DAD9D7` | `#F6E9D9` | `#C7C0D0` | `#EDE6F6` | `#EEECED` | `#568493` |

**Membership test -- base colors only:** a Morandi-family color has an RGB
chroma spread -- `max(R,G,B) - min(R,G,B)` -- of **<= 65, and typically <=
45**, with lightness between **35% and 95%**. Ramp steps off an admitted base
are exempt (C3).

**Contrast is not optional.** Every swatch clears 4.5:1 against either black
or white text -- but only against one of them. Pick the text color per swatch
and verify the ratio.

---

## Structure rules (what a value set cannot decide for you)

### H1 -- Rank first, then subtract

Before styling, name what the reader should see **first**, second, third.
Express the top rank in **at most two** channels (size, weight, lightness,
position, isolation). Emphasis is bought by subtraction: emphasize four things
and there is no first thing.

### H2 -- Space inside a group is smaller than space around it

The gap **within** a group (an original line and its translation) is at least
one full step of the T2 spacing set smaller than the gap **around** it (the
gap between pairs). Reach for distance before borders and dividers.

### H3 -- One alignment axis per block

One block gets **one** axis. Every subtitle line -- original, translation and
partial, of both sources -- starts on one left edge, after the source marks'
column while the marks show, so a growing partial never shifts its earlier
words sideways; settings rows stay left-aligned. Every edge sits on the T2
spacing set.

### H4 -- Fix a small type scale

**<= 7 text styles**, each a size-and-weight pair with a named job (original
line, translation line, partial line, mark, settings heading, settings body,
help text). State line height per style. **Measure <=
~90 characters**: a longer line wraps. Deliver hierarchy with size and weight
before reaching for color.

### H5 -- Color is a set of roles, and never the only carrier

- **Roles, not values:** surface (2-3 depths), content (original,
  translation, partial), mark, one accent, semantic states.
- **Lightness carries rank, hue carries meaning, chroma carries loudness.**
- **No meaning is carried by color alone.** Every state is also said by an
  icon, label, weight or position. The test: it must survive a greyscale copy.
- **A theme is a remap, never an inversion.**

**Not covered: optical correction.** Where number and eye disagree the eye
wins; a human reviewer must look for it.

---

## Categorized display rules

### G1 -- Classify before drawing

Sort the elements into sets on one logical level at a time (source: PC or
microphone; line kind: original, translation, partial; status marks). Name
each set and state the level it sits on.

### G2 -- Same set looks the same; different sets look different

- **Within a set:** identical color, size, spacing and layout method.
- **Between sets:** a difference **visible at a glance** in color, size,
  spacing or layout method. One ramp step apart is not a difference.
- **Color alone is not enough:** if color is the only lever that differs, the
  sets are also named -- the source mark, a label.

### G3 -- One figure per set, nested as the sets nest

- Every member of a set sits inside **one** enclosing figure. Peer sets share
  the identical figure; change the figure only for a difference in kind.
- **Progressive sets step along one ramp:** evenly spaced, monotonic steps of
  lightness or transparency on one base color (older pairs fading as they
  scroll up), at most 5 steps, with the direction stated.
- Figures nest exactly as the sets nest and never cross.

### G4 -- Rounded rectangle by default

One corner radius on every figure. Other shapes only when the user asks for a
livelier look -- ask first.

---

## V1. Subtitle window application

**If building the subtitle window or a theme** ->

- **Rank (H1):** the newest original line ranks first (size and position);
  its translation ranks second (smaller, a quieter tone); older pairs recede
  by one ramp step each.
- **Readability over any video:** text outline or shadow, and text contrast
  of at least 4.5:1 against the window background -- for *Outline only*,
  against the text's own outline; for the glass themes, against the
  background at its default opacity composited over pure black and over pure
  white, the worse of the two. Every built-in theme meets this, proved by a
  test; a user color below it draws a warning and is still allowed (DI2).
- **Status is never carried by color alone:** the source mark, the saving
  mark, the red recording dot (labeled "REC"), the mark for a source switched
  off, "falling behind", "not translated" and "stopped" each carry an icon or
  a text label as well (H5).
- **Chinese and English in one line:** the font token names a family with CJK
  coverage, or a fallback list whose first CJK-capable face renders Chinese;
  a test renders the mixed example from `translation.md` TR3 with no missing
  glyph.
- **Themes are token sets:** switching a theme or a user setting re-points
  semantic tokens and reaches the live window without a restart (T3, DI2).

---

## Self-check before delivering a view

- [ ] Direction picked by the user from 3-4 proposals, or picked and named
      because the user asked not to wait; no named default without a reason.
- [ ] A raw-value scan of the composed layer returns nothing, or every hit is
      named with its reason -- state the count observed (T1, T5).
- [ ] Every dimension has a declared value set (T2); the composed layer
      consumes semantic tokens (T3); every exception is named (T4).
- [ ] Base colors <= 3 excluding pure white/black; every extra tone is a
      lightness or transparency step; every invented base is Morandi (C1-C3).
- [ ] Every text/background pair verified at >= 4.5:1 in every built-in theme.
- [ ] One element ranks first, in at most two channels (H1); within-group
      space at least one step tighter than around-group space (H2); one axis
      per block (H3); <= 7 text styles, line height stated, measure <= ~90
      characters (H4); a greyscale copy loses no meaning (H5).
- [ ] Sets named on one level (G1); within-set identical, between-set visible
      at a glance (G2); one figure per set, nested, ordered sets on one stated
      ramp (G3); one corner radius (G4).
- [ ] V1 holds: newest original first, contrast in every theme, status with
      icon or label, CJK glyphs present, themes switch live.
- [ ] Optical correction looked for by a human.
