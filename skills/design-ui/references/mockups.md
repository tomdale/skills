# HTML mockups

Use when building a standalone HTML mockup or interactive prototype to compare layouts, states, flows, or motion before changing product code.

## Visual design and fidelity

Derive palette, typography, surfaces, corners, elevation, density, and controls from the target context (the existing product, platform, brand, or medium). For an existing product, read and reuse its tokens, typefaces, and component patterns. For a new product or direction, build a visual language suited to its subject and audience.

Match fidelity to the question the mockup answers:

- Low fidelity (grey boxes, real labels, plain type) for exploring information architecture, reading order, or structural layout alternatives.
- Mid fidelity for working through hierarchy, copy, spacing, and interactive flow.
- High fidelity matching the target surface for judging visual craft, state transitions, motion, or final feel.

## Capabilities

Include the controls and behaviors the task requires, and omit controls that serve no decision.

- Save the mockup in task storage outside the product tree as one standalone HTML file (or one self-contained folder when bundling local images or fonts) so exploration files never enter product commits and a reviewer can open it directly in a browser without a build step.
- Add variant switching or a side-by-side view when comparing structurally distinct options against identical real content.
- Provide state and scenario controls covering typical and extreme real content (empty, sparse, dense, overflowing text, loading, error, and domain edge cases).
- Implement real interactive behavior for the flows under review (hover, focus order, keyboard navigation, selection, disclosure, filtering, form input, and state transitions) when interaction affects the decision.
- Support the target viewport or container widths through responsive layout or explicit width presets when the surface spans narrow and wide spaces.
- Render in the theme the target surface uses; when the target surface supports multiple themes, include a theme switch (defaulting to the target's default or the system theme) and keep every component in sync with the active theme unless the target context mixes surfaces.
- Include motion controls when time-based transitions are in scope: play and replay, slow-motion speed (including 0.25x), a steppable clock or scrubber for frame capture, and `prefers-reduced-motion` support (see `prototyping-ui-motion`).
- Keep review chrome (variant pickers, scenario selectors, width presets, and playback controls) clearly separated outside the mocked surface so evaluation controls never mix with the product UI.

## Structure and layout

- Express content rank through position, size, spacing, and alignment before adding containers or borders.
- Use one consistent spacing scale with tighter space inside groups than between groups.
- Align comparable fields along shared edges and columns.
- Constrain text measure and give pages and containers explicit margins so prose wraps comfortably at every target width.
- Handle overflow explicitly by defining wrapping, truncation, scroll regions, and sticky boundaries for the longest realistic values.
- Keep initial state deterministic and expose controls through semantic HTML, keyboard focus, and ARIA roles so browser automation can drive and screenshot every state.

## Report

Link the mockup file, state the target context and fidelity level, list the variants, states, widths, and themes checked, and point out what to compare.
