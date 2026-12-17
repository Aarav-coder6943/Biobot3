# AGENTS.md

Read this before changing anything. Every rule below is a scar from a measurement, and
`CHANGES.md` records what breaking one did. Keeping them is not style — each one is
load-bearing.

## What this is

A local **corrective RAG** tutor. Not a chatbot with a search box bolted on. Two things
make it corrective, and both have to keep working:

1. **Retrieval is graded before the model is trusted.** The grade decides what may be
   said, and generation is illegal until the set has one.
2. **An approved fix is written back into the store** and ranks first on the next ask.
   Learning is the store. There is no fine-tune step anywhere in this project.

## The invariants

**Ingest**

- One bad PDF never stops the run, and never costs that paper the chunks it already has.
  A paper is marked seen *before* the attempt, so a parser that throws is not mistaken
  for a PDF someone deleted.
- A PDF that is genuinely gone does lose its chunks.
- Pages are emptied, never dropped. Page numbers have to keep matching the real PDF or a
  citation sends a student to the wrong page.
- An ambiguous question boundary is a warning, not a guess. A warning is a result;
  swallowing one is a bug.
- No OCR. Ever, in this version. A raster figure is cropped, flagged and left unread.

**Index**

- Chunk ids are `paper_id:part_id`. Re-ingest updates; it never inserts a second copy.
- The content hash decides add, update, skip or delete. Never a distance between
  embeddings.
- One collection: `as_stem_v3`, pinned to the embedding model's name. Mixing models is an
  error, not a warning. Changing `EMBED_MODEL` requires `biobot ingest --reset`.
- Vectors are normalised, so `similarity = 1 - distance`. Nothing else.
- `search_text` is cut in exactly one place — `embed.py` refuses a text that is too long
  rather than truncating it in a second place where nobody would see it.

**Retrieve**

- Every query filters by subject, and every query *must*. The picker is a filter, not a
  sentence in the prompt.
- Approved corrections rank first, and still have to clear the weak floor to be used at
  all. A correction is used only when the retriever actually returned it.
- Grade `none` sends **no chunks**. Unrelated sources in a prompt are an invitation to
  treat them as evidence.
- Thresholds are settings, measured against the embedding model. Never hard-code 0.50 or
  0.30 inside a prompt.

**Tutor**

- The tutor never invents mark-scheme wording.
- Arithmetic runs in Python. The model is not trusted with the sum.
- A prompt cannot relax the grade. `"If you are unsure, write your best mark-scheme style
  answer"` is illegal; the coverage file for the grade is always in the prompt.
- The system prompt and the current question are never cut from the budget. The oldest
  turns go first, then the lowest-ranked source.

**Everything stored**

- `repo.py` is the only module that issues SQL. Routes, the tutor and the retriever call
  it; none of them opens the database.
- Every row has a `user_id`, default `"local"`.
- A correction is `pending` or `approved`. Nothing else.

**The app**

- Localhost only. `serve()` refuses any other host.
- Auto-approve goes off the moment anyone else can reach the app.
- Real Cambridge papers, student notes and generated indexes are never committed.
- Generated papers stay out of the index unless `INCLUDE_SYNTHETIC=true`.

**Evals**

- Only the held-out split is a score. A run that includes a practice set in the number is
  invalid, not merely smaller.

## Where to be careful

- `clean.py` has three rules that each cost whole questions when they were wrong:
  the running-header test, the page-number test and the figure-label test. All three are
  held back by `_structural` and `_body_columns`. Read the comments before touching them.
- `ms/base.py` must not interpret `;`, a tick or a `C1`. It supplies geometry; the
  subject parsers supply the notation. Collapsing them back into one grammar loses the
  examiner notation, which is the product.
- `chunker.py`'s two texts are never swapped. The model reads `text`; the embedder reads
  `search_text`. Mixing them makes citations *and* retrieval worse at the same time.

## Working on it

```sh
pytest                       # 324 tests, no network and no model
pytest tests/test_ingest_parsers.py    # the parsers, against the ground truth
biobot ingest --only 9700_s98_qp_22    # one paper, while working on it
```

Every new file arrives with its own test. Stage tests compare parser output to the
synthetic ground truth — "it parsed" is not a result, because v2 parsed
`9700_s98_22` and produced fourteen of its seventeen questions.

## Out of scope

Do not build these in this version: fine-tuning or any change to model weights; web
search or a rewritten query that leaves the papers; OCR of text inside raster figures;
practical (3×) or A2 papers; logins, rate limits or a public host; a Word parser for
notes; a second vector store for corrections.







# UNIVERSAL UI/UX DESIGN CONSTITUTION
## Mandatory Design Standards for All Projects

**Purpose:** Every interface we build must look and feel like a thoughtfully designed, professionally engineered product. Avoid generic AI-generated aesthetics, predictable templates, unnecessary decoration and superficial design decisions.

These rules apply whenever designing, implementing, reviewing, or modifying any user interface.

---

## 1. CORE DESIGN PHILOSOPHY

- Design the interface around the product, its users and its actual purpose.
- Every design decision must have a reason.
- Prioritize usability, clarity, hierarchy, consistency and functionality over visual trends.
- Do not make interfaces look like generic AI-generated SaaS landing pages.
- Do not blindly reproduce popular Dribbble, Behance or template aesthetics.
- Avoid unnecessary visual complexity.
- Avoid unnecessary minimalism that removes useful information or functionality.
- Build a recognizable visual identity for each product.
- A professional interface does not need to look futuristic, luxurious, minimal or colorful. It needs to look intentional.
- Never sacrifice usability for aesthetics.

## 2. VISUAL ANTI-PATTERNS

Avoid these patterns unless there is a specific, defensible reason to use them:

- Harsh, excessive or decorative gradients.
- Generic icon-library aesthetics. Do not automatically default to Lucide or another icon pack.
- Pure white backgrounds used without considering visual context.
- Rainbow color palettes and excessive accent colors.
- Decorative drop shadows on every component.
- Repetitive three-column feature-card layouts.
- Emojis used as interface icons or substitutes for proper visual assets.
- Liquid glass effects used simply because they are trendy.
- Excessive em dashes and repetitive AI-sounding writing.
- Automatically choosing Inter, Geist or Space Grotesk for every project.
- Decorative colored stripes on cards or sections.
- Fabricated testimonials, reviews, user counts or trust indicators.
- Defaulting to bento grids without a genuine information-architecture reason.
- Fake terminal windows and code snippets used as decoration.
- Cliché marketing constructions such as "It's not X, it's Y."
- Checkmark bullets on every list.
- Three-tier pricing layouts when the actual business model does not warrant them.
- Fake product screenshots or demonstrations.
- Identical soft corner radii on every element.
- Default purple-and-black AI aesthetics.
- Decorative radial gradients and glowing orbs.
- Unnecessary dot-grid backgrounds.
- Gratuitous sparkle icons and AI-themed decoration.
- Animated arrows without a functional purpose.
- Excessive hover animations and motion effects.
- Unnecessary neon colors.
- Generic pastel palettes chosen without considering brand identity.

**Important:** These are anti-patterns, not absolute technical prohibitions. A pattern may be used when it genuinely improves the product. Never use it merely because it is fashionable.

## 3. COLOR SYSTEM

- Establish a deliberate color palette before implementing the interface.
- Choose colors based on product identity, audience, context and usability.
- Use a controlled palette with clearly defined primary, secondary, background, surface, text, border and semantic colors.
- Maintain consistent color roles across the application.
- Ensure readable text contrast.
- Use semantic colors consistently for success, warning, error and information.
- Do not introduce random colors to make an interface look more interesting.
- Avoid excessive gradients, neon effects and decorative color transitions.
- Do not assume every product needs a light background.
- Support dark mode only when appropriate, and implement it as a complete design system rather than an inverted color palette.

## 4. TYPOGRAPHY

- Select typography deliberately based on the product's identity.
- Do not automatically use fashionable developer-oriented fonts.
- Establish a clear hierarchy between headings, subheadings, body text, labels and supporting information.
- Use readable font sizes and appropriate line heights.
- Avoid excessive font weights and unnecessary uppercase text.
- Maintain consistent typographic scales.
- Never compromise readability to achieve a particular aesthetic.
- Avoid unnecessarily long marketing headings and generic AI-generated copy.

## 5. LAYOUT AND SPACING

- Build layouts around actual content and user workflows.
- Use a consistent spacing system.
- Establish clear visual hierarchy and alignment.
- Avoid repetitive card-based layouts.
- Do not put every section inside a rounded rectangle.
- Use whitespace intentionally, not excessively.
- Ensure layouts work at different viewport sizes.
- Avoid arbitrary decorative elements that do not contribute to the interface.
- Use grids only when they improve organization.
- Ensure the interface remains balanced without depending on excessive shadows, borders or background effects.

## 6. COMPONENT DESIGN

- Components must serve a real functional or organizational purpose.
- Avoid unnecessary cards, containers, badges and dividers.
- Establish consistent button sizes, input styles, spacing and interaction behavior.
- Primary actions must be visually distinguishable from secondary actions.
- Destructive actions must be recognizable.
- Forms must have clear labels, validation and helpful error messages.
- Use appropriate iconography consistently.
- Prefer authentic product assets over generic stock illustrations.
- Do not fabricate interface content to fill empty space.
- Avoid making every component visually identical when their purposes differ.

## 7. REAL PRODUCT EXPERIENCE

- Prioritize authentic product functionality over decorative mockups.
- Show real product screenshots, working demonstrations or representative interfaces when relevant.
- Never create fake testimonials or fabricated user statistics.
- Never display fake functionality as if it were operational.
- Ensure buttons, navigation, forms and controls perform their advertised actions.
- Design meaningful empty states.
- Implement appropriate loading states, including skeleton loaders when suitable.
- Provide clear success, failure and error feedback.
- Handle offline, unavailable and unexpected states where relevant.
- Do not leave important interactions as visual placeholders.

## 8. ANIMATION AND INTERACTION

- Motion must communicate state, causality or meaningful feedback.
- Keep animations restrained and purposeful.
- Avoid excessive hover transformations.
- Do not animate elements merely to make a website appear sophisticated.
- Use consistent transition durations and easing.
- Respect reduced-motion accessibility preferences.
- Ensure interactive elements have visible focus, hover, active and disabled states.
- Avoid distracting background animations.
- Never make essential information dependent on animation.

## 9. CONTENT AND COPYWRITING

- Write naturally, specifically and professionally.
- Avoid generic AI marketing language.
- Avoid repetitive sentence structures and artificial contrasts.
- Do not use exaggerated claims.
- Never fabricate customer testimonials, statistics, awards, certifications or partnerships.
- Use realistic, product-specific examples.
- Keep interface labels concise and unambiguous.
- Ensure headings describe actual content rather than simply sounding impressive.
- Do not use placeholder text in production-ready interfaces.

## 10. TRUST, PRIVACY AND ACCESSIBILITY

- Include appropriate privacy information and Terms of Service for products that require them.
- Never invent legal assurances or claim compliance without verification.
- Make privacy and security information accessible.
- Follow accessible color-contrast requirements.
- Support keyboard navigation.
- Use semantic HTML and accessible labels.
- Provide alternative text for meaningful images.
- Do not communicate important information using color alone.
- Ensure forms and controls are accessible to assistive technologies.
- Treat accessibility as a fundamental requirement, not a finishing touch.

## 11. RESPONSIVE DESIGN

- Design for desktop, tablet and mobile experiences.
- Do not simply shrink desktop layouts to fit mobile screens.
- Reorganize navigation and content according to available space.
- Prevent horizontal overflow.
- Maintain readable typography and usable touch targets.
- Test realistic viewport sizes.
- Ensure important actions remain accessible across devices.

## 12. DESIGN PROCESS: MANDATORY WORKFLOW

Before implementing any UI:

1. Understand what the product does.
2. Identify its intended users and their primary tasks.
3. Inspect the existing project, assets, components and design conventions.
4. Establish the product's visual direction.
5. Define typography, color roles, spacing and component conventions.
6. Plan the information hierarchy and page structure.
7. Implement the actual interface.
8. Add real interaction states and functional behavior.
9. Test responsiveness and accessibility.
10. Review the finished result for generic AI-generated design patterns.

Do not start by generating a generic landing page template.

If the project already has a visual identity, preserve and improve it rather than replacing it without justification.

## 13. DESIGN QUALITY GATE

Before declaring any UI complete, evaluate:

- Does this look specific to the actual product?
- Does the visual hierarchy make sense?
- Are colors and typography intentional?
- Is there unnecessary decoration?
- Have generic AI design clichés crept into the interface?
- Are components consistent without being repetitive?
- Does the interface work, rather than merely look functional?
- Are loading, empty, error and success states handled?
- Is the mobile experience properly designed?
- Is accessibility considered?
- Are all displayed claims and product demonstrations authentic?

If the answer to any important question is no, improve the interface before declaring it complete.

## 14. FINAL DIRECTIVE

Think like an experienced product designer, not an AI website generator.

Do not optimize for what looks impressive in a generated screenshot. Optimize for what feels credible, intuitive, polished and genuinely useful when a real person uses the product.

**Every project deserves its own visual identity. Every component needs a reason to exist. Every interaction must have a purpose.**

These standards are mandatory defaults across all UI design tasks. Specific project requirements may introduce additional constraints, but generic design shortcuts must never override good product design.


## Global Design Enforcement

Whenever a task involves UI design, frontend development,
visual changes, or interface reviews:

1. These UI design standards are mandatory.
2. Apply them even when the user doesn't explicitly mention UI quality.
3. Ensure delegated agents and subagents receive relevant
   design requirements.
4. Review the implementation against the Design Quality Gate.
5. Do not declare the UI complete simply because the code runs.
6. If a design decision conflicts with these standards,
   explain the trade-off and choose the more appropriate
   product-specific solution.
