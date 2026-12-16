# Design

Load this for visual design, brand identity, UI, CSS, accessibility and design review.

## Think about

- **Preserve what was approved.** When one element is rejected, replace that element and keep the composition, content and structure that were accepted. Show the replacement in place.
- **Do not turn one criticism into a blanket rule.** "Remove the AI-looking image" about one hero is not "never use generated images".
- **Identity expresses purpose.** It must say what the product does for its users and must not resemble a known brand. If it does, start fresh rather than patch. Give the palette as hex values with their roles, type choices with reasons, and one concrete application (an app icon, a payment screen).
- **Compare against references section by section:** sequence, hierarchy, hero, spacing, motion, footer.
- **Motion** should be visible and purposeful, and match the reference when one is given.
- **Vary imagery** across a system instead of repeating one image.
- **Accessibility is design.** Compute contrast against WCAG (Web Content Accessibility Guidelines) 2.2 with `python3 tools/contrast.py FG BG`, and give the nearest passing color. Support right-to-left layouts with CSS logical properties (`margin-inline-start`, `inset-inline-end`, `text-align: start`), `dir` on the root, bidirectional isolation for mixed text (`unicode-bidi: isolate`, `<bdi>`), and mirrored icons only where direction carries meaning.
- **Review material goes in one artifact** the reviewer can open without downloading pieces.

## Worked cases

`playbook.md` holds rules learned from {name}'s real design decisions and client revisions.
