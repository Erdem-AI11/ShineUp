# Second audit: purple, and the old look on rarely seen screens

Screens opened in light and dark (screenshots kept outside the repository): first run, home, editor,
About, feedback, help centre, Shine Up Pro, recycle bin, What's new, live control, export menu, pen
palette, effects, background drawer, signatures, slide master, all text, phone remote, a question box,
a toast, the download card, the start-up card's update states and the setup window.

## Purple removed

- **Templates.** The "Shine" theme (Quiz night) is charcoal, white and red-orange with a serif title; slides
  made from no theme get the red-orange accent. Other built-in themes had no purple.
- **Content defaults.** Table header, poll bars, action buttons, outline colour, pen and highlighter
  palettes (violet and lavender became teal and peach), chart series (violet became slate), background
  presets and their lights (Midnight, Dusk, Neon, glow default), slide-look colours, shape quick styles
  (Night Owl, Aura, the split palette), the pen tool icons and the empty-page pattern.
- **Interface.** Effects, signatures, pen palette, chart editor, market art, the open-presentation pill,
  canvas selection fill, the duotone fallback icons.
- **Images.** assets/brand: cover.jpg, shineup-new.jpg, wordmark.png and mark-source.png redrawn in the
  new identity (one-colour mark, serif name). Nothing references the old purple pictures.
- Saved presentations keep their own colours.

## Old look converted

- **Update card** (before Shine Up opens): white or charcoal card, the mark and the serif name, the
  current version and the new one with a short red-orange arrow, a stack of sheets ruled line by line
  as the download goes on, a thin red-orange rule with the amount and speed in small grey type. A failed
  download asks on the card: Try again (red-orange) or Continue (flat).
- **Update tab**: serif title, a flat "3.1.0 → 3.1.1" tag, flat keys, the red-orange for Update now.
- **Setup window**: follows Windows' light or dark setting; flat sheet side panel with the logo tile,
  the serif name and the steps; serif titles; flat keys; a thin rule for progress; no tagline.
- **Classic installer wizard** (only when the setup window cannot start): installer/wizard*.bmp and
  wizard-small*.bmp in the identity, ready for installer.iss (WizardImageFile / WizardSmallImageFile).
- **Message boxes**: Qt's round blue icons became a thin ring with its sign in the ink (red-orange for
  warnings).
- **About**: the name in the serif.
- **Pro, recycle bin, What's new**: on the page itself instead of a grey rounded panel; Pro's feature
  cards flat with a hairline; the recycle bin's title in the serif.
