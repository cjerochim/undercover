# Brand

The dashboard follows design A, "Quiet Ledger": warm neutrals, one solid ink, rounded cards with no outline, and a single blue that marks what needs a handler.

## Fonts

From Google Fonts:

- **Everything**: Geist, one font across the product, with tabular figures for amounts and counts
- **Identifiers and the agent's trace** (claim and policy ids, tool names, arguments and responses): Geist Mono

## Colors

| Role | Light | Dark |
|---|---|---|
| Page | `#FBFBF9` | `#0E0E0F` |
| Card | `#F1F1EE` | `#18181A` |
| Inset (lists, chips, an open row) | `#FFFFFF` | `#232326` |
| Ink | `#1F1F1D` | `#F2F2EF` |
| Muted text | `#62625B` | `#9C9C97` |
| Lines | `#E2E2DD` | `#2E2E32` |
| Solid (buttons, bars, the inverse card) | `#3A3A37`, white text | `#D9D9D4`, `#141414` text |
| Needs a handler | `#3B5BDB` on `#E7ECFD`, text `#1E3A9E` | `#8EA6FF` on `#1F2A4D`, text `#B9C8FF` |
| Approve | `#1D7A4C` | `#6FD39C` |
| Decline | `#B3261E` | `#FF8F87` |
| Refer | `#8A5A00` | `#E7B84B` |
| Backend up | `#1F8A55` | `#5BC48A` |

The UI is mostly ink on neutrals. Blue is only for what waits on a handler: the sign-off pill, its squares and its stage bar. Outcome colors are for the outcome's word, never for fills.

Pills, such as a claim's status, sit on the inset color with a dot and muted text; the sign-off pill uses the blue tint with darker blue text (lighter in dark mode). Text on a pill, a button or a card has at least 4.5:1 contrast in both modes.

## Surfaces and shape

- Cards are rounded (28px for the queue's cards, 24px on the claim page, 16px inside them) with no outline.
- Light and dark follow the system until a handler picks one with the header's toggle, which the browser remembers.
- Changing theme is a 400ms color crossfade with no change in layout.

## Motion

- Rows, evidence panels and trace steps open in place by height, with the chevron turning on the same curve.
- Bars grow to their share after a row opens.
- Status pills sit in a fixed column, so a label change never moves the row.
- With reduced motion on, nothing animates.

## Avoid

- Borders on one edge of a card, and thin lines across the top of the page
- Gradient fills and heavy shadows (the trace drawer is the one raised surface)
- Accent colors beyond the blue and the outcome words

## Tone

Plain business English in US spelling. Short labels, no jargon and no exclamation marks. Money is in US dollars, such as $1,250.00.
