# Third-party notices

HorizonUI itself is licensed under Apache-2.0 by HorizonLoop SRL (see LICENSE and NOTICE). It depends on the following third-party
software. Versions are those installed at the time of writing; licences were checked with
`npm view <package> license`.

Full licence texts are in the `licenses/` folder next to this file, one per package, copied verbatim from the installed packages: `Inter-OFL-1.1.txt` and `JetBrainsMono-OFL-1.1.txt` (fonts, redistributed inside `dist/horizon-ui.css`), `react-MIT.txt`, `radix-ui-MIT.txt` (also covers the `@radix-ui/*` packages, which carry the same text), `lucide-react-ISC-MIT.txt` (ISC with MIT portions), `clsx-MIT.txt`, `tailwind-merge-MIT.txt`, `tailwindcss-MIT.txt` and `floating-ui-MIT.txt` (covers the `@floating-ui/*` packages). Anyone redistributing the built CSS must ship the two font licence files with it.

## React / React DOM

- Packages: `react`, `react-dom`
- Version: 19.3.0
- Licence: MIT
- Copyright: Copyright (c) Meta Platforms, Inc. and affiliates.
- Licence text: https://github.com/facebook/react/blob/main/LICENSE

## Radix UI

- Package: `radix-ui`
- Version: 1.6.7
- Licence: MIT
- Copyright: Copyright (c) 2022 WorkOS
- Licence text: https://github.com/radix-ui/primitives/blob/main/LICENSE

## Lucide

- Package: `lucide-react`
- Version: 1.49.0
- Licence: ISC (portions MIT)
- Copyright: Copyright (c) 2026 Lucide Icons and Contributors; portions Copyright (c) 2013-present Cole Bemis
- Licence text: https://github.com/lucide-icons/lucide/blob/main/LICENSE

## clsx

- Package: `clsx`
- Version: 2.1.1
- Licence: MIT
- Copyright: Copyright (c) Luke Edwards
- Licence text: https://github.com/lukeed/clsx/blob/master/license

## tailwind-merge

- Package: `tailwind-merge`
- Version: 3.7.0
- Licence: MIT
- Copyright: Copyright (c) 2021 Dany Castillo
- Licence text: https://github.com/dcastil/tailwind-merge/blob/main/LICENSE.md

## Tailwind CSS (build-time)

- Packages: `tailwindcss`, `@tailwindcss/cli`
- Version: 4.3.3
- Licence: MIT
- Copyright: Copyright (c) Tailwind Labs, Inc.
- Licence text: https://github.com/tailwindlabs/tailwindcss/blob/main/LICENSE

## Inter (font)

- Package: `@fontsource-variable/inter`
- Version: 5.3.0
- Licence: SIL Open Font License 1.1
- Copyright: Copyright 2016 The Inter Project Authors (https://github.com/rsms/inter)
- Licence text: https://github.com/rsms/inter/blob/master/LICENSE.txt

## JetBrains Mono (font)

- Package: `@fontsource-variable/jetbrains-mono`
- Version: 5.3.0
- Licence: SIL Open Font License 1.1
- Copyright: Copyright 2020 The JetBrains Mono Project Authors (https://github.com/JetBrains/JetBrainsMono)
- Licence text: https://github.com/JetBrains/JetBrainsMono/blob/master/OFL.txt

## Runtime dependencies installed with the package (ruling R98)

`radix-ui`, `lucide-react`, `clsx` and `tailwind-merge` are listed in `dependencies` and are external to `dist/index.js`: they are installed alongside HorizonUI, not copied into it. The packages below are what those dependencies pull in at runtime. Versions and licences are read from each package.json. Licence texts are in each package under node_modules and in its repository.

### Radix UI packages (MIT)

`radix-ui` and the `@radix-ui/*` packages it re-exports, same copyright holder as the Radix UI entry above:

- `@radix-ui/number` 1.1.3 (MIT)
- `@radix-ui/primitive` 1.1.7 (MIT)
- `@radix-ui/react-arrow` 1.1.15 (MIT)
- `@radix-ui/react-compose-refs` 1.1.5 (MIT)
- `@radix-ui/react-context` 1.2.2 (MIT)
- `@radix-ui/react-direction` 1.1.4 (MIT)
- `@radix-ui/react-dismissable-layer` 1.1.19 (MIT)
- `@radix-ui/react-id` 1.1.4 (MIT)
- `@radix-ui/react-popper` 1.3.7 (MIT)
- `@radix-ui/react-portal` 1.1.17 (MIT)
- `@radix-ui/react-presence` 1.1.10 (MIT)
- `@radix-ui/react-primitive` 2.1.10 (MIT)
- `@radix-ui/react-scroll-area` 1.2.18 (MIT)
- `@radix-ui/react-slot` 1.3.3 (MIT)
- `@radix-ui/react-tooltip` 1.2.16 (MIT)
- `@radix-ui/react-use-callback-ref` 1.1.4 (MIT)
- `@radix-ui/react-use-controllable-state` 1.2.6 (MIT)
- `@radix-ui/react-use-effect-event` 0.0.5 (MIT)
- `@radix-ui/react-use-layout-effect` 1.1.4 (MIT)
- `@radix-ui/react-use-size` 1.1.4 (MIT)
- `@radix-ui/react-visually-hidden` 1.2.11 (MIT)

### Other transitive packages

- `@floating-ui/core` 1.8.0 (MIT)
- `@floating-ui/dom` 1.8.0 (MIT)
- `@floating-ui/react-dom` 2.1.9 (MIT)
- `@floating-ui/utils` 0.2.12 (MIT)

`react`, `react-dom`, `react/jsx-runtime` are external peer dependencies. `lucide-react`, `clsx` and `tailwind-merge` are external dependencies listed above in their own sections.

This list reflects the Radix packages in use as of Task 6. When a later task uses more Radix primitives, add the packages it pulls in (for example react-remove-scroll, aria-hidden, tslib) from `npm ls --all radix-ui`.

## A2UI specification (vendored schemas)

- Files: `a2ui/spec/v1_0/catalog_definition.json`, `common_types.json`, `agent_to_renderer.json`, `basic_catalog.json` (the A2UI 1.0 catalog meta-schema, common types, agent-to-renderer message schema and basic catalog, copied verbatim from `@a2ui/web_core` 0.16.1 and unchanged in 0.17.0, identical to https://a2ui.org/specification/v1_0/). `a2ui/catalog.json` includes the basic catalog's component and function definitions.
- Licence: Apache-2.0
- Copyright: Copyright 2024 Google LLC
- Licence text: `a2ui/spec/LICENSE`, from https://github.com/a2ui-project/a2ui

## @horizonloop/a2ui (packages/a2ui)

Runtime dependencies, installed with the package and not bundled into its `dist`:

- `@a2ui/react`, `@a2ui/web_core` 0.17.0 (Apache-2.0, Copyright 2024 Google LLC)
- `zod` 3.25.76 (MIT, Copyright (c) 2025 Colin McDonnell)
- `lucide-react` (see Lucide above)
- `@openuidev/react-lang` 1.2.0 (MIT, Copyright (c) 2011-2024 Thesys Inc.), an optional peer dependency used by `@horizonloop/a2ui/openui`

## bluedoc's browser bundles

bluedoc ships HorizonUI as browser scripts built by bluedoc's `tools/build_vendor.sh` from the @horizonloop/ui 0.4.1 sources,
with esbuild 0.28.2. Each script ends with the licence comments of the code it bundles. React and ReactDOM come
from `react.js` (React's own production builds, MIT, `licenses/react-MIT.txt`); `react/jsx-runtime` is bundled from React.

### horizon-ui.js (@horizonloop/ui 0.4.1, Apache-2.0)

- `@floating-ui/core` 1.8.0 (MIT): `licenses/floating-ui-MIT.txt`
- `@floating-ui/dom` 1.8.0 (MIT): `licenses/floating-ui-MIT.txt`
- `@floating-ui/react-dom` 2.1.9 (MIT): `licenses/floating-ui-MIT.txt`
- `@floating-ui/utils` 0.2.12 (MIT): `licenses/floating-ui-MIT.txt`
- `@radix-ui/number` 1.1.3 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/primitive` 1.1.7 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-accordion` 1.2.20 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-arrow` 1.1.15 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-checkbox` 1.3.11 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-collapsible` 1.1.20 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-collection` 1.1.15 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-compose-refs` 1.1.5 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-context` 1.2.2 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-context-menu` 2.3.7 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-dialog` 1.1.23 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-direction` 1.1.4 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-dismissable-layer` 1.1.19 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-dropdown-menu` 2.1.24 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-focus-guards` 1.1.6 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-focus-scope` 1.1.16 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-hover-card` 1.1.23 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-id` 1.1.4 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-menu` 2.1.24 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-popover` 1.1.23 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-popper` 1.3.7 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-portal` 1.1.17 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-presence` 1.1.10 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-primitive` 2.1.10 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-radio-group` 1.4.7 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-roving-focus` 1.1.19 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-scroll-area` 1.2.18 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-select` 2.3.7 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-separator` 1.1.15 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-slider` 1.4.7 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-slot` 1.3.3 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-switch` 1.3.7 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-tabs` 1.1.21 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-toggle` 1.1.18 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-toggle-group` 1.1.19 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-toolbar` 1.1.19 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-tooltip` 1.2.16 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-use-callback-ref` 1.1.4 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-use-controllable-state` 1.2.6 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-use-effect-event` 0.0.5 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-use-is-hydrated` 0.1.3 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-use-layout-effect` 1.1.4 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-use-previous` 1.1.4 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-use-size` 1.1.4 (MIT): `licenses/radix-ui-MIT.txt`
- `@radix-ui/react-visually-hidden` 1.2.11 (MIT): `licenses/radix-ui-MIT.txt`
- `aria-hidden` 1.2.6 (MIT): `licenses/aria-hidden-MIT.txt`
- `clsx` 2.1.1 (MIT): `licenses/clsx-MIT.txt`
- `get-nonce` 1.0.1 (MIT): `licenses/get-nonce-MIT.txt`
- `lucide-react` 1.49.0 (ISC): `licenses/lucide-react-ISC-MIT.txt`
- `react` 19.3.0 (MIT): `licenses/react-MIT.txt`
- `react-remove-scroll` 2.7.2 (MIT): `licenses/react-remove-scroll-MIT.txt`
- `react-remove-scroll-bar` 2.3.8 (MIT): `licenses/react-remove-scroll-bar-MIT.txt`
- `react-style-singleton` 2.2.3 (MIT): `licenses/react-style-singleton-MIT.txt`
- `tailwind-merge` 3.7.0 (MIT): `licenses/tailwind-merge-MIT.txt`
- `tslib` 2.8.1 (0BSD): `licenses/tslib-0BSD.txt`
- `use-callback-ref` 1.3.3 (MIT): `licenses/use-callback-ref-MIT.txt`
- `use-sidecar` 1.1.3 (MIT): `licenses/use-sidecar-MIT.txt`

### horizon-ui.css

Built with `tailwindcss` and `@tailwindcss/cli` (MIT, `licenses/tailwindcss-MIT.txt`); it embeds the Inter and JetBrains Mono
fonts (SIL Open Font License 1.1, `licenses/Inter-OFL-1.1.txt` and `licenses/JetBrainsMono-OFL-1.1.txt`).
