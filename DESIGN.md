# Mazhar Apps design guide

## Palette and type

The shared palette adapts [Meridian Blue by serafimcloud](https://21st.dev/community/themes/meridian-blue). The source of truth for both modes is [app.css](assets/css/app.css).

| Role | Light | Dark |
| --- | --- | --- |
| Canvas | `#eef0f3` | `#14171c` |
| Surface | `#ffffff` | `#1c2027` |
| Text | `#181b21` | `#e6e9ef` |
| Primary action | `#3b608f` | `#8caed6` |
| Border | `#c9cfd8` | `#353c48` |

Use Bricolage Grotesque for headings, Geist for controls and body copy, and Geist Mono for data. The light theme opens by default. Save explicit theme choices on the device.

## Components

- Start each app panel and tool page with its name. Keep category names in filters. Omit decorative sequence numbers, including on movie and TV results. Keep useful counts, dates, and scores.
- Category filters adapt [shadcn/ui Tabs](https://21st.dev/@shadcn/components/tabs) with a muted tray and a raised selected option. Use pressed buttons because the controls filter one set of items.
- The [Shadcn Space keyboard search](https://21st.dev/@shadcnspace/components/kbd-04) pairs an inset magnifier with a platform-aware shortcut. Keep slash as an alternative.
- Preserve visible focus and the reduced-motion setting. At narrow widths stack panels and keep the search field at least 16px.

## Artwork

Higgsfield generated the three transparent WebP files in `assets/img/`. The directory uses the app stack in its header and reuses the globe and film slate on each tool page. Use empty alt text for this decorative art. Keep images local so search and navigation do not depend on a generation service.
