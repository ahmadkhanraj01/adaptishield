---
name: frontend-design
description: Use when building or restyling any web UI (pages, components, dashboards, landing pages, apps). Drives deliberate design choices for palette, type, layout, motion, and copy, and enforces a baseline for responsiveness and accessibility.
---

# Frontend design

Treat every UI task as a design brief, not a code task. The goal is an interface that looks chosen for this product and works for everyone.

## 1. Pin down the brief first

Before writing code, state in two or three lines:
- What the product is and who uses it.
- The single job this screen has to do.
- Any constraints already in the repo (framework, design tokens, component library, brand colors).

If the repo already has a design system, follow it. Do not invent a new look inside an existing product. If the brief is vague, propose one concrete interpretation and proceed.

## 2. Write a short design plan

Keep it compact and put it in your reply before the code:
- **Color:** 4 to 6 named hex values (background, surface, text, muted text, accent, danger). Check text contrast.
- **Type:** one or two families and their roles. If two, make them clearly different. Set a scale (for example 1.25 ratio) and fix the weights you will use.
- **Layout:** one sentence on structure, plus a small ASCII wireframe for anything non-trivial. State alignment (left, centered) and spacing unit (4px or 8px base).
- **Signature move:** the one thing a person will remember. Everything else stays quiet.

Then check the plan against the brief. If a choice is what you would pick for any similar page, change it and say what you changed.

## 3. Avoid the defaults

These are the usual tells of generated UI. Use them only when the brief asks for them:
- Purple-to-blue gradients, glassmorphism, and glowing blobs as decoration.
- Every section as an identical rounded card with the same soft shadow.
- Fade-and-slide-up on every section, hover lift on every card.
- Hero with a big number, a small label, and a gradient accent.
- An all-caps tracked eyebrow above every heading.
- Numbered markers (01, 02, 03) on content that is not a sequence.
- Default font stacks (Inter, system-ui) chosen out of habit.

## 4. Typography

- Body line length under 80 characters. Give serif body text a little more line height than sans.
- Use at most 3 sizes per screen region and 2 to 3 weights overall.
- Use tabular numerals for tables and dashboards.
- Let large type carry personality; keep small type neutral and readable (16px minimum body on mobile).

## 5. Layout and components

- Build mobile first, then widen. Test at 360px, 768px, and 1280px.
- Use CSS grid and flexbox with `gap`. Avoid fixed heights on text containers.
- Use design tokens (CSS variables) for color, space, radius, and shadow. Vary radius and elevation by hierarchy, not one value everywhere.
- Prefer semantic HTML (`header`, `nav`, `main`, `button`, `label`) over styled `div`s.
- Avoid CSS specificity collisions: keep selectors flat, and check that section padding classes do not cancel each other.
- Cover all states: empty, loading, error, disabled, and long content.

## 6. Motion

- Motion should explain a change (opened, saved, moved), not decorate.
- One orchestrated entrance at most per page.
- Keep durations between 120ms and 300ms. Animate `transform` and `opacity` only.
- Respect `prefers-reduced-motion`.

## 7. Quality floor

Do not ship without:
- Visible keyboard focus on every interactive element.
- Color contrast of at least 4.5:1 for body text, 3:1 for large text and UI borders.
- Touch targets of at least 44px.
- Alt text on meaningful images, empty alt on decorative ones.
- Form inputs with real labels and clear error text.
- No horizontal scroll at any width.
- Both light and dark behavior considered, even if only one is shipped.

## 8. Copy

- Write from the user's side. Name things by what the user does, not how the system works.
- Buttons say what happens: "Save changes", not "Submit".
- Keep one name for one action across the flow.
- Errors say what went wrong and how to fix it. Empty states say what to do next.
- Sentence case, plain verbs, no filler.

## 9. Self-critique before finishing

Review the result as if someone else made it:
- Remove one decorative element.
- Squint test: is the hierarchy obvious in two seconds?
- Resize to mobile and tab through with the keyboard.
- If a screenshot or browser tool is available, take one and fix what looks off.

In the final reply, list what you built, the palette and fonts used, and any assumptions. Keep it short.
